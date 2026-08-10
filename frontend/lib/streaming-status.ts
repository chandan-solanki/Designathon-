import { useSyncExternalStore } from "react";

// Lets components outside the chat tree (PageTransition, in the app shell)
// know a chat answer is actively revealing, so route changes mid-stream skip
// their enter/exit animation instead of visually competing with it — see
// hooks/use-chat-stream.ts, the only writer. Same useSyncExternalStore +
// module-level-counter shape as lib/conversation-overlay.ts's
// useConversationOverlayVersion, minus the cross-tab storage listener (this
// state is tab-local by nature, there's nothing to sync).
let streaming = false;
const listeners = new Set<() => void>();

export function setChatStreaming(next: boolean): void {
  if (streaming === next) return;
  streaming = next;
  for (const listener of listeners) listener();
}

function subscribe(callback: () => void): () => void {
  listeners.add(callback);
  return () => listeners.delete(callback);
}

export function useIsChatStreaming(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => streaming,
    () => false
  );
}
