"use client";

import { useEffect } from "react";

import { useUserSettings } from "@/lib/user-settings";

const CHAT_WIDTH_PX: Record<string, string> = {
  narrow: "40rem",
  default: "48rem",
  wide: "64rem",
};

// Renders nothing — just keeps <html>'s data-* attributes and the
// --chat-max-width CSS var in sync with localStorage-backed settings, the
// same "no visual output, side effect only" shape as ThemeProvider's own
// class-on-<html> approach (see providers.tsx).
export function SettingsEffects() {
  const [settings] = useUserSettings();

  useEffect(() => {
    const root = document.documentElement;
    root.dataset.fontSize = settings.fontSize;
    root.dataset.compact = String(settings.compact);
    root.style.setProperty("--chat-max-width", CHAT_WIDTH_PX[settings.chatWidth] ?? CHAT_WIDTH_PX.default);
  }, [settings.fontSize, settings.compact, settings.chatWidth]);

  return null;
}
