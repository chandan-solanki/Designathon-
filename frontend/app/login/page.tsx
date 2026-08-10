"use client";

import { motion } from "framer-motion";
import {
  FileTextIcon,
  ScrollTextIcon,
  ShieldCheckIcon,
  SparklesIcon,
  type LucideIcon,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useAuth } from "@/hooks/use-auth";
import { isMicrosoftLoginConfigured, showDeveloperSection, showMicrosoftSection } from "@/lib/auth-mode";
import { classifyError } from "@/lib/error-utils";
import { DEMO_PERSONAS } from "@/types/auth";

function MicrosoftLogo({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 21 21" className={className} aria-hidden="true">
      <rect x="1" y="1" width="9" height="9" fill="#F25022" />
      <rect x="11" y="1" width="9" height="9" fill="#7FBA00" />
      <rect x="1" y="11" width="9" height="9" fill="#00A4EF" />
      <rect x="11" y="11" width="9" height="9" fill="#FFB900" />
    </svg>
  );
}

function Spinner() {
  return <div className="size-4 shrink-0 animate-spin rounded-full border-2 border-muted border-t-primary" />;
}

/** What the product actually does — each line is a capability verified in the
 *  codebase, not marketing copy. */
const CAPABILITIES: { icon: LucideIcon; title: string; body: string }[] = [
  {
    icon: FileTextIcon,
    title: "Answers you can verify",
    body: "Every claim carries a numbered citation back to its source document, page and section.",
  },
  {
    icon: ShieldCheckIcon,
    title: "Access-controlled retrieval",
    body: "Your security groups filter results inside the vector search, before anything is ranked or shown.",
  },
  {
    icon: ScrollTextIcon,
    title: "A complete audit trail",
    body: "Every question, and the exact passages that answered it, is recorded and reviewable.",
  },
];

/** The brand half. Deliberately one dark treatment in both themes — a split
 *  sign-in reads as a single branded surface, not a component that inverts. */
function BrandPanel() {
  return (
    <aside
      className="relative hidden overflow-hidden lg:flex lg:flex-col lg:justify-between lg:p-12 xl:p-16"
      style={{
        backgroundColor: "oklch(0.205 0.042 258)",
        backgroundImage: [
          "radial-gradient(120% 85% at 12% -5%, oklch(0.45 0.095 258 / 0.55), transparent 62%)",
          "radial-gradient(95% 75% at 105% 105%, oklch(0.40 0.10 272 / 0.42), transparent 58%)",
        ].join(", "),
      }}
    >
      {/* Fine grid, then a vignette to keep it from competing with the type. */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 opacity-[0.06]"
        style={{
          backgroundImage:
            "linear-gradient(to right, #fff 1px, transparent 1px), linear-gradient(to bottom, #fff 1px, transparent 1px)",
          backgroundSize: "56px 56px",
        }}
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0"
        style={{ backgroundImage: "radial-gradient(75% 60% at 50% 45%, transparent, oklch(0.16 0.04 258 / 0.5))" }}
      />

      <div className="relative flex items-center gap-2.5">
        <span className="flex size-8 items-center justify-center rounded-lg bg-white/12 text-white ring-1 ring-white/15">
          <SparklesIcon className="size-4" aria-hidden="true" />
        </span>
        <span className="text-sm font-semibold tracking-tight text-white">Knowledge Assistant</span>
      </div>

      <div className="relative flex max-w-lg flex-col gap-10">
        <div className="flex flex-col gap-4">
          <h2 className="font-heading text-[2.5rem] leading-[1.15] font-semibold tracking-tight text-white text-balance">
            Ask anything. Get the passage it came from.
          </h2>
          <p className="text-[0.9375rem] leading-relaxed text-white/60">
            An enterprise retrieval assistant over your own documents — grounded, cited, and scoped to what each
            person is cleared to read.
          </p>
        </div>

        <ul className="flex flex-col gap-6">
          {CAPABILITIES.map(({ icon: Icon, title, body }) => (
            <li key={title} className="flex gap-3.5">
              <span className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-lg bg-white/8 text-white/80 ring-1 ring-white/10">
                <Icon className="size-4" aria-hidden="true" />
              </span>
              <div className="flex flex-col gap-1">
                <span className="text-sm font-medium text-white">{title}</span>
                <span className="text-sm leading-relaxed text-white/50">{body}</span>
              </div>
            </li>
          ))}
        </ul>
      </div>

      <p className="relative text-xs text-white/35">
        Retrieval-augmented generation over Azure OpenAI, AI Search and Entra ID.
      </p>
    </aside>
  );
}

export default function LoginPage() {
  const { loginDev, loginMicrosoft, isAuthenticated, isLoading } = useAuth();
  const router = useRouter();
  const [selectedEmail, setSelectedEmail] = useState<string | null>(null);
  const [devPending, setDevPending] = useState(false);
  const [microsoftPending, setMicrosoftPending] = useState(false);

  useEffect(() => {
    if (!isLoading && isAuthenticated) {
      router.replace("/dashboard");
    }
  }, [isLoading, isAuthenticated, router]);

  async function handleDevLogin() {
    if (!selectedEmail) return;
    setDevPending(true);
    try {
      await loginDev(selectedEmail);
      router.replace("/dashboard");
    } catch (err) {
      const info = classifyError(err);
      toast.error(info.title, { description: info.message });
      setDevPending(false);
    }
  }

  async function handleMicrosoftLogin() {
    setMicrosoftPending(true);
    try {
      await loginMicrosoft();
      router.replace("/dashboard");
    } catch (err) {
      const info = classifyError(err);
      toast.error(info.title, { description: info.message });
    } finally {
      setMicrosoftPending(false);
    }
  }

  const selectedPersona = DEMO_PERSONAS.find((persona) => persona.email === selectedEmail) ?? null;
  const anyPending = devPending || microsoftPending;
  const noMethodConfigured = !showMicrosoftSection && !showDeveloperSection;

  return (
    <div className="grid min-h-dvh bg-background lg:grid-cols-[1.1fr_1fr]">
      <BrandPanel />

      <main className="flex flex-col items-center justify-center px-5 py-12 sm:px-8">
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.25, ease: [0.4, 0, 0.2, 1] }}
          className="flex w-full max-w-sm flex-col gap-7"
        >
          {/* Mobile keeps the mark — the brand panel is desktop-only. */}
          <div className="flex flex-col gap-2">
            <span className="flex size-9 items-center justify-center rounded-xl bg-primary text-primary-foreground lg:hidden">
              <SparklesIcon className="size-4.5" aria-hidden="true" />
            </span>
            <h1 className="font-heading text-section text-foreground">Sign in</h1>
            <p className="text-sm text-muted-foreground">
              Continue to the Enterprise RAG Knowledge Assistant.
            </p>
          </div>

          {noMethodConfigured && (
            <p className="rounded-xl bg-warning/10 px-4 py-3 text-sm text-warning">
              No sign-in method is enabled. Set NEXT_PUBLIC_AUTH_MODE or NEXT_PUBLIC_ENABLE_DEV_LOGIN.
            </p>
          )}

          {/* Both methods share one surface — two stacked cards read as two
              competing products rather than one sign-in. */}
          <div className="flex flex-col gap-6 rounded-2xl bg-card p-6 ring-1 ring-foreground/8 dark:ring-foreground/12">
            {showMicrosoftSection && (
              <section className="flex flex-col gap-3">
                {/* wrap + nowrap heading: at 390px the badge otherwise squeezes
                    "Enterprise Login" onto two lines. */}
                <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1.5">
                  <h2 className="whitespace-nowrap text-sm font-semibold text-foreground">Enterprise Login</h2>
                  <Badge variant="secondary">Recommended for Production</Badge>
                </div>
                <Button
                  size="lg"
                  variant="outline"
                  disabled={anyPending || !isMicrosoftLoginConfigured}
                  onClick={handleMicrosoftLogin}
                  className="h-11 w-full justify-center gap-2.5 text-sm font-medium"
                >
                  {microsoftPending ? <Spinner /> : <MicrosoftLogo className="size-4" />}
                  Sign in with Microsoft
                </Button>
                {!isMicrosoftLoginConfigured && (
                  <p className="text-xs leading-relaxed text-muted-foreground">
                    Microsoft sign-in isn&apos;t configured yet — set NEXT_PUBLIC_AZURE_TENANT_ID and
                    NEXT_PUBLIC_AZURE_CLIENT_ID.
                  </p>
                )}
              </section>
            )}

            {/* "OR" stays in the a11y tree — it carries the real meaning that
                these are alternatives; only the rules are decorative. */}
            {showMicrosoftSection && showDeveloperSection && (
              <div className="flex items-center gap-3">
                <span className="h-px flex-1 bg-border" aria-hidden="true" />
                <span className="text-[0.6875rem] font-medium tracking-wider text-muted-foreground">OR</span>
                <span className="h-px flex-1 bg-border" aria-hidden="true" />
              </div>
            )}

            {showDeveloperSection && (
              <section className="flex flex-col gap-3">
                <div className="flex flex-col gap-0.5">
                  <h2 className="text-sm font-semibold text-foreground">Developer Login</h2>
                  <p className="text-xs text-muted-foreground">For local development and demonstrations.</p>
                </div>

                <Select value={selectedEmail} onValueChange={setSelectedEmail} disabled={anyPending}>
                  <SelectTrigger className="h-11 w-full" aria-label="Select a user">
                    {/* SelectValue renders the raw value, which here is the
                        email — show the persona's name instead. */}
                    <SelectValue placeholder="Select a user">
                      {selectedPersona?.displayName ?? "Select a user"}
                    </SelectValue>
                  </SelectTrigger>
                  <SelectContent>
                    {DEMO_PERSONAS.map((persona) => (
                      <SelectItem key={persona.email} value={persona.email} className="py-2">
                        <span className="flex items-center gap-2.5">
                          {/* aria-hidden: the initials are a visual echo of the
                              name beside them, and would otherwise be prepended
                              to the option's accessible name. */}
                          <span
                            aria-hidden="true"
                            className="flex size-7 shrink-0 items-center justify-center rounded-full bg-primary/10 text-[0.65rem] font-semibold text-primary"
                          >
                            {persona.displayName.slice(0, 2).toUpperCase()}
                          </span>
                          <span className="flex flex-col leading-tight">
                            <span className="text-sm">{persona.displayName}</span>
                            <span className="text-xs font-normal text-muted-foreground">
                              {persona.email}
                            </span>
                          </span>
                        </span>
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>

                {selectedPersona && (
                  <motion.div
                    initial={{ opacity: 0, y: -4 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.15, ease: [0.4, 0, 0.2, 1] }}
                    className="flex items-center gap-3 rounded-xl bg-muted/50 p-3"
                  >
                    <Avatar size="lg">
                      <AvatarFallback>{selectedPersona.displayName.slice(0, 2).toUpperCase()}</AvatarFallback>
                    </Avatar>
                    <div className="flex min-w-0 flex-1 flex-col gap-1.5">
                      <span className="truncate text-sm font-medium text-foreground">
                        {selectedPersona.displayName}
                      </span>
                      {/* The groups that will actually scope this session's retrieval. */}
                      <div className="flex flex-wrap gap-1">
                        {selectedPersona.groups.map((group) => (
                          <Badge key={group} variant="secondary">
                            {group}
                          </Badge>
                        ))}
                      </div>
                    </div>
                  </motion.div>
                )}

                <Button
                  size="lg"
                  disabled={!selectedEmail || anyPending}
                  onClick={handleDevLogin}
                  className="h-11 w-full justify-center gap-2 text-sm font-medium"
                >
                  {devPending && <Spinner />}
                  Continue
                </Button>
              </section>
            )}
          </div>

          {showDeveloperSection && (
            <p className="text-xs leading-relaxed text-muted-foreground">
              Production uses Microsoft Entra ID. Developer Login exists for testing because the shared training
              tenant does not allow creating test users or assigning users to custom security groups.
            </p>
          )}
        </motion.div>
      </main>
    </div>
  );
}
