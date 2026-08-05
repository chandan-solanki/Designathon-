"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

// Chat input focus flag: Ctrl+/ needs to work from any page, not just while
// already on /chat, so when the user isn't there yet this sets a flag,
// navigates to /chat, and chat-input.tsx's own mount effect picks it up and
// focuses itself once it exists in the DOM — a plain ref can't reach across
// the navigation, but sessionStorage survives it.
const FOCUS_FLAG_KEY = "rag.focus_chat_input";
const CHAT_INPUT_ID = "chat-message-input";

export function consumeChatInputFocusRequest(): boolean {
  if (typeof window === "undefined") return false;
  const requested = window.sessionStorage.getItem(FOCUS_FLAG_KEY) === "1";
  if (requested) window.sessionStorage.removeItem(FOCUS_FLAG_KEY);
  return requested;
}

export { CHAT_INPUT_ID };

// Ctrl+K (command palette) is self-contained in components/command-palette.tsx
// — it owns its own open state and listens for its own shortcut. This hook
// only owns Ctrl+/ (focus chat input), mounted once app-wide via
// app/providers.tsx's <GlobalShortcuts/>.
export function useGlobalKeyboardShortcuts(): void {
  const router = useRouter();

  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      const isModifier = event.ctrlKey || event.metaKey;
      if (!isModifier || event.key !== "/") return;

      event.preventDefault();
      const textarea = document.getElementById(CHAT_INPUT_ID);
      if (textarea) {
        textarea.focus();
        return;
      }
      window.sessionStorage.setItem(FOCUS_FLAG_KEY, "1");
      router.push("/chat");
    }

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [router]);
}
