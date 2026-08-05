import { useSyncExternalStore } from "react";

// Purely client-side UI preferences (theme is intentionally excluded — that
// already lives in next-themes via ThemeProvider, no need for a second
// source of truth). localStorage-backed, not per-user: these are "how this
// browser likes to look", not conversation/document data, so unlike
// conversation-overlay.ts there's no need to scope by user id.
export type FontSize = "sm" | "md" | "lg";
export type ChatWidth = "narrow" | "default" | "wide";
export type StreamingSpeed = "slow" | "normal" | "fast" | "instant";

export interface UserSettings {
  fontSize: FontSize;
  compact: boolean;
  chatWidth: ChatWidth;
  streamingSpeed: StreamingSpeed;
}

export const DEFAULT_SETTINGS: UserSettings = {
  fontSize: "md",
  compact: false,
  chatWidth: "default",
  streamingSpeed: "normal",
};

const STORAGE_KEY = "rag.user_settings";
const CHANGE_EVENT = "rag.user_settings.change";

// useSyncExternalStore requires getSnapshot to return a referentially stable
// value between calls unless the underlying data actually changed (it's
// called on every render to detect tearing) — parsing a fresh object out of
// localStorage every time would return a new reference each render and
// trigger React's "getSnapshot should be cached" infinite-loop guard, so the
// parsed result is cached and only rebuilt when the raw string differs.
let cachedRaw: string | null | undefined;
let cachedSettings: UserSettings = DEFAULT_SETTINGS;

function readSettings(): UserSettings {
  if (typeof window === "undefined") return DEFAULT_SETTINGS;
  const raw = window.localStorage.getItem(STORAGE_KEY);
  if (raw === cachedRaw) return cachedSettings;
  cachedRaw = raw;
  try {
    cachedSettings = raw ? { ...DEFAULT_SETTINGS, ...(JSON.parse(raw) as Partial<UserSettings>) } : DEFAULT_SETTINGS;
  } catch {
    cachedSettings = DEFAULT_SETTINGS;
  }
  return cachedSettings;
}

export function getUserSettings(): UserSettings {
  return readSettings();
}

export function setUserSettings(patch: Partial<UserSettings>): void {
  if (typeof window === "undefined") return;
  const next = { ...readSettings(), ...patch };
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  window.dispatchEvent(new CustomEvent(CHANGE_EVENT));
}

function subscribe(callback: () => void): () => void {
  window.addEventListener(CHANGE_EVENT, callback);
  window.addEventListener("storage", callback);
  return () => {
    window.removeEventListener(CHANGE_EVENT, callback);
    window.removeEventListener("storage", callback);
  };
}

// useSyncExternalStore (not useState+useEffect) so every consumer — the
// Settings page, useChatStream's speed lookup, SettingsEffects — re-renders
// in lockstep the instant any of them calls setUserSettings(), including
// across browser tabs via the native "storage" event.
export function useUserSettings(): [UserSettings, (patch: Partial<UserSettings>) => void] {
  const settings = useSyncExternalStore(subscribe, readSettings, () => DEFAULT_SETTINGS);
  return [settings, setUserSettings];
}

const STREAMING_SPEED_MULTIPLIER: Record<StreamingSpeed, number> = {
  slow: 2,
  normal: 1,
  fast: 0.4,
  instant: 0,
};

export function getStreamingSpeedMultiplier(): number {
  return STREAMING_SPEED_MULTIPLIER[readSettings().streamingSpeed];
}
