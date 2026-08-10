# Frontend Guide

Working in the Next.js application.

---

## 1. Stack

Next.js 15.5 (App Router, Turbopack), React 19, TypeScript (strict), Tailwind CSS v4,
`@base-ui/react` primitives, TanStack React Query v5, axios, framer-motion, react-markdown +
rehype-highlight, recharts, sonner, MSAL, react-hook-form + zod. Vitest + Testing Library for unit
tests, Playwright for end-to-end.

The path alias `@/*` maps to the project root.

```bash
cd frontend
npm install
npm run dev          # next dev --turbopack, :3000
npm run build        # next build --turbopack
npm run lint         # eslint
npm run test         # vitest run
npm run test:e2e     # playwright test
```

## 2. Layout

```
app/
├── layout.tsx            root: fonts, metadata, skip link, <Providers>
├── providers.tsx         the whole client provider stack
├── page.tsx              "/" → redirects to /dashboard or /login
├── globals.css           Tailwind v4 theme, tokens, keyframes, markdown styles
├── login/page.tsx        unauthenticated login
└── (app)/                authenticated route group
    ├── layout.tsx        AuthGuard + sidebar + banner + page transition
    ├── error.tsx         error boundary for the group
    ├── dashboard/  chat/  documents/  search/  settings/  audit-log/
components/
├── chat/                 chat surface, bubbles, markdown, citations, conversation rows
├── layout/               guards, sidebar, top bar, banners, transitions, theme toggle
├── dashboard/            stat cards, charts, quick actions
├── documents/            upload dialog, detail sheet, bulk actions, badges
├── search/               chunk cards, highlighting, score badges, history panel
├── ui/                   base-ui/shadcn-style primitives
├── command-palette.tsx
└── error-boundary.tsx
hooks/     lib/     services/     types/     e2e/
```

There is **no `middleware.ts`**, no Route Handlers and no Server Actions. The only server-side
behaviour is the rewrite in `next.config.ts`.

## 3. Routing

| URL | Admin-only | Purpose |
| --- | --- | --- |
| `/` | — | Redirects based on auth state |
| `/login` | — | Microsoft and/or Developer login |
| `/dashboard` | yes | Stats, charts, recent activity |
| `/chat`, `/chat/[sessionId]` | no | Conversation |
| `/documents` | yes | Document management |
| `/search` | no | Search Explorer |
| `/settings` | no | Browser-local preferences |
| `/audit-log` | yes | Audit entries |

The `(app)` route group does not appear in URLs; it exists to apply one layout to every
authenticated page.

```tsx
<AuthGuard>
  <div className="flex h-dvh flex-col overflow-hidden bg-background">
    <LockBodyScroll /><DocumentStatusWatcher /><BackendStatusBanner /><MobileTopbar />
    <div className="flex min-h-0 flex-1">
      <div className="hidden md:flex"><Sidebar /></div>
      <main id="main-content"><PageTransition>{children}</PageTransition></main>
    </div>
  </div>
</AuthGuard>
```

**Guards.** `AuthGuard` wraps the whole group and redirects to `/login` when unauthenticated.
`AdminGuard` is applied *inside* each admin page rather than in the layout, and redirects
non-admins to `/chat`. Both render a spinner while `isLoading` so no protected content flashes
before the check completes.

> `AdminGuard` is a **UI gate only** — the underlying endpoints are not group-scoped. See
> [SECURITY.md](SECURITY.md) §7.

Every page except `/login` and `/` has a `loading.tsx` skeleton, so route navigation never shows a
blank frame.

## 4. Providers

```tsx
<ThemeProvider attribute="class" defaultTheme="system" enableSystem disableTransitionOnChange>
  <MsalProvider instance={msalInstance}>
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <TooltipProvider>
          <LazyMotion features={domMax} strict={false}>
            <MotionConfig reducedMotion="user">
              <SettingsEffects />
              <GlobalShortcuts />
              {children}
              <CommandPalette />
              <Toaster position="top-right" />
```

Order matters: theming outermost (it writes a class on `<html>`), then MSAL, then React Query, then
auth (which needs both), then UI concerns.

`MsalProvider` is safe to mount with an unconfigured (empty `clientId`) instance — construction and
`initialize()` do not throw; only an actual `loginPopup()` would, and the login page never calls
one while `isMicrosoftLoginConfigured` is false.

## 5. Data layer

**React Query defaults** (`lib/query-client.ts`):

```ts
{ staleTime: 30_000, retry: 1, refetchOnWindowFocus: false }
```

Chosen for a data set that changes on user action rather than continuously; aggressive refetching
would mean constant background load for no benefit.

**axios** (`lib/api-client.ts`): `baseURL: "/api/v1"` — same-origin, because Next.js proxies to
FastAPI. A request interceptor attaches the bearer token; a response interceptor handles 401
globally by clearing the session, toasting "Session expired" and redirecting to `/login`.

**Services** — one module per backend resource, each function calling exactly one endpoint:

| Module | Functions |
| --- | --- |
| `auth-service` | `devLogin` |
| `chat-service` | `listChatSessions`, `getSessionMessages`, `streamChat` |
| `documents-service` | `listDocuments`, `getDocument`, `uploadDocument`, `deleteDocument`, `reindexDocument` |
| `search-service` | `runSearch` |
| `audit-service` | `listAuditLog` |
| `health-service` | `getHealth` |
| `microsoft-auth-service` | `loginWithMicrosoft`, `restoreMicrosoftSession`, `logoutMicrosoft` |

`streamChat` is the one function that bypasses axios: `EventSource` cannot send a POST body or an
`Authorization` header, so it uses `fetch` and parses SSE frames from the response reader.

**Hooks** — one per resource, plus the chat streaming hook:

| Hook | Notable behaviour |
| --- | --- |
| `useDocuments` | Polls every 3 s **only while** a document is in a non-terminal status |
| `useSessionMessages` | 5-minute `staleTime` — history is append-only |
| `useAuditLog` | `keepPreviousData` so "Load more" does not flash empty |
| `useHealth` | `retry: 0`, 20 s poll, refetches on focus (overrides the global default) |
| `useSearch` | A **mutation**, so results are not cached across navigations |
| `useDocumentStatusNotifications` | Mounted once app-wide; gated on `isAdmin`; toasts on transitions into `indexed`/`failed` |
| `useChatStream` | SSE consumption plus client-side reveal pacing |

## 6. Chat streaming on the client

The backend replays a finished answer with no pacing, so over localhost it can arrive in a single
burst. `useChatStream` paces the reveal itself:

```ts
const REVEAL_CHUNK_SIZE = 3;      // characters per tick
const REVEAL_INTERVAL_MS = 15;
const RESOLVE_DELAY_MS = 450;     // pause before the Sources panel appears
```

Multipliers from Settings: `slow: 2`, `normal: 1`, `fast: 0.4`, `instant: 0` (whole answer in one
tick). Read once per send, not reactively mid-stream.

Four phases drive the UI: `waiting` → `revealing` → `resolving` → `done`, announced through an
`aria-live` region.

`stopGeneration()` aborts the request if it is genuinely in flight and otherwise fast-forwards to
whatever is buffered. `regenerate()` re-sends the previous user message as a new turn — there is no
backend regenerate endpoint.

## 7. Client-only features

Several product features have no backend endpoint and live entirely in `localStorage`. Knowing
which is essential — they behave differently from server state.

| Feature | Module | Key |
| --- | --- | --- |
| Conversation rename / pin / hide / duplicate | `lib/conversation-overlay.ts` | `rag.conversation_overlay.{userId}`, `rag.local_sessions.{userId}` |
| Search history (recent + saved) | `lib/search-history.ts` | `rag.search_history.{recent,saved}.{userId}` |
| UI preferences | `lib/user-settings.ts` | `rag.user_settings` |
| Uploaded file sizes | `lib/document-size-cache.ts` | `rag.document_sizes` |
| Sidebar collapsed state | `components/layout/sidebar.tsx` | `sidebar-collapsed` |
| Conversation export (MD / JSON / print-to-PDF) | `lib/conversation-export.ts` | — |

Rules when touching these:

- **Scope by user ID** where the data is user-specific. Several personas share one browser during
  demos; leaking one persona's conversation list into another's would be a visible bug.
- **Disclose the limitation in the UI.** The delete dialog says the conversation is removed "from
  your conversation list on this device"; the storage card says "Known for N of M documents". Do
  not let the UI imply server persistence it does not have.
- **Use `useConversationOverlayVersion()`** to react to changes — it is a `useSyncExternalStore`
  over a custom event plus the native `storage` event, so edits made in one component update
  others (and other tabs).

## 8. Styling and theming

**Tailwind v4, CSS-first.** There is no `tailwind.config.*`; the theme is an `@theme inline` block
in `app/globals.css`.

**Fonts.** Geist (UI), Geist Mono (code and metadata), Source Serif 4 — the serif is reserved for
AI answer prose (`.font-content` on `.markdown-body`), with markdown headings and tables pulled
back to the UI font.

**Typography scale.** One named size per role, each bundling line-height, weight and tracking:
`text-display`, `text-section`, `text-card-title`, `text-nav-item`, `text-button`, `text-field`,
`text-chat-user`, `text-chat-assistant`, `text-citation-filename`, and others. Prefer these over
stacking `text-sm font-medium leading-tight`.

> These custom scales are registered with `extendTailwindMerge` in `lib/utils.ts`. Without that,
> `tailwind-merge` treats names like `text-sidebar` as colors and silently drops the size utility.
> Adding a new named size means registering it there too.

**Color tokens** are oklch custom properties defined on `:root` and `.dark`: background,
foreground, card, popover, primary (+ `primary-hover`), secondary, muted, accent, destructive,
success, warning, border, input, ring, and eight `sidebar-*` tokens. Charts use a fixed CVD-safe
hex palette with separate light and dark values.

Theme switching is `next-themes` with `attribute="class"` and a `@custom-variant dark` rule.

## 9. Motion

`LazyMotion` with `domMax` (needed for `layoutId` shared-element transitions) and
`<MotionConfig reducedMotion="user">`, which makes every motion component honour
`prefers-reduced-motion` automatically. A global `@media (prefers-reduced-motion: reduce)` block in
`globals.css` covers the CSS-driven animations that `MotionConfig` cannot reach.

Shared vocabulary in `lib/motion.ts`:

```ts
export const EASE_OUT = [0.4, 0, 0.2, 1];
export const DURATION = { tap: 0.12, fast: 0.15, base: 0.2, slow: 0.3 };
export const staggerContainer = { visible: { transition: { staggerChildren: 0.04 } } };
export const staggerItem = { hidden: { opacity: 0, y: 8 }, visible: { opacity: 1, y: 0, ... } };
```

Use these rather than inventing durations. Two constraints:

- **Import `m`, not `motion`** — `LazyMotion` only benefits from the smaller `m` components.
- **Page transitions are suppressed while chat is streaming** (`lib/streaming-status.ts`), so a
  route change mid-answer does not compete visually with the reveal.

Dropdowns and dialogs animate through CSS (`tw-animate-css` driven by base-ui's `data-open` /
`data-closed`) rather than framer-motion, because base-ui already handles exit-before-unmount
correctly. Do not convert them.

## 10. Components

`components/ui/` holds base-ui-backed primitives (`button`, `dialog`, `select`, `dropdown-menu`,
`sheet`, `tabs`, `tooltip`, `checkbox`, `progress`, `avatar`, `scroll-area`, `separator`) plus
plain-Tailwind ones (`card`, `table`, `input`, `textarea`, `label`, `skeleton`, `alert`, `badge`)
and app helpers (`copy-button`, `empty-state`, `error-state`, `sonner`).

Two implementation notes worth knowing:

- **`Button` uses base-ui's render-prop pattern** (`render={<Link href="…" />}`), not `asChild`.
  There is no `loading` prop; call sites compose a spinner into the children.
- **The sidebar's conversation list virtualizes conditionally** — `@tanstack/react-virtual` engages
  only above 40 rows. Below that, `getScrollElement` returns `null`, which is what actually
  disables the scroll listener; returning the real ref unconditionally re-rendered the whole
  sidebar on every scroll tick.

## 11. Environment variables

| Variable | Scope | Effect |
| --- | --- | --- |
| `BACKEND_API_URL` | server | Rewrite destination. Default `http://localhost:8000` |
| `NEXT_PUBLIC_AUTH_MODE` | client | `mock` / `entra` / `hybrid` (default) |
| `NEXT_PUBLIC_ENABLE_DEV_LOGIN` | client | Only `"false"` disables Developer Login |
| `NEXT_PUBLIC_AZURE_TENANT_ID` | client | MSAL authority |
| `NEXT_PUBLIC_AZURE_CLIENT_ID` | client | MSAL client; must match the backend's `AZURE_CLIENT_ID` |
| `NEXT_PUBLIC_AZURE_REDIRECT_URI` | client | Default `http://localhost:3000` |

> `frontend/.env.example` also lists `SESSION_COOKIE_NAME` and
> `APPLICATIONINSIGHTS_CONNECTION_STRING`. **Neither is read anywhere in the frontend source.**

**`BACKEND_API_URL` is baked in at build time** for production builds, because it is read inside
`rewrites()`. Changing it requires a rebuild, not a restart. In `next dev` it is read per server
start.

## 12. Adding things

**A page** — create `app/(app)/<name>/page.tsx` with `"use client"` if it uses hooks, add a
`loading.tsx` skeleton, add the route to `NAV_ITEMS` in `sidebar.tsx` (with `adminOnly` if
appropriate), and wrap the JSX in `<AdminGuard>` if it is admin-only. Consider adding it to the
command palette.

**A data hook** — add the endpoint function to the relevant `services/` module, then a hook with a
stable query key. Invalidate related keys from mutations.

**A form** — react-hook-form with a zod resolver, following `upload-dialog.tsx`.

**A toast** — `toast.success` / `.error` / `.warning` from sonner. Errors should pass
`classifyError(err)` output so the message is user-facing rather than raw exception text.

## 13. Accessibility

Maintained deliberately; keep it that way:

- A skip-to-main-content link in the root layout.
- Chat phase changes announced via `aria-live="polite"`.
- `aria-label` on icon-only controls — note that a `combobox` does **not** derive its accessible
  name from placeholder text, so `SelectTrigger` needs an explicit label.
- `prefers-reduced-motion` honoured by both motion systems.
- Focus-visible rings on every interactive element; dialogs trap focus and close on Escape via the
  base-ui primitives.

## 14. Gotchas

- **`m`, not `motion`** — otherwise `LazyMotion` gains nothing.
- **`BACKEND_API_URL` is build-time** for production builds.
- **`base-ui` `Select` treats `null` and `undefined` differently**: `null` is controlled-with-nothing,
  `undefined` is uncontrolled. Passing `value={x ?? undefined}` makes a controlled select look
  uncontrolled on first render and warns.
- **Register new typography scales with `extendTailwindMerge`** or the utility gets stripped.
- **Do not add `AdminGuard` to the `(app)` layout** — it would lock non-admins out of `/chat`.
- **Client-only features must not imply server persistence** in their copy.
