"use client";

import { MonitorIcon, MoonIcon, SunIcon } from "lucide-react";
import { useTheme } from "next-themes";
import { useEffect, useState } from "react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useUserSettings, type ChatWidth, type FontSize, type StreamingSpeed } from "@/lib/user-settings";
import { cn } from "@/lib/utils";

const THEME_OPTIONS = [
  { value: "system", label: "System", icon: MonitorIcon },
  { value: "light", label: "Light", icon: SunIcon },
  { value: "dark", label: "Dark", icon: MoonIcon },
] as const;

const FONT_SIZE_OPTIONS: { value: FontSize; label: string }[] = [
  { value: "sm", label: "Small" },
  { value: "md", label: "Default" },
  { value: "lg", label: "Large" },
];

const CHAT_WIDTH_OPTIONS: { value: ChatWidth; label: string }[] = [
  { value: "narrow", label: "Narrow" },
  { value: "default", label: "Default" },
  { value: "wide", label: "Wide" },
];

const STREAMING_SPEED_OPTIONS: { value: StreamingSpeed; label: string }[] = [
  { value: "slow", label: "Slow" },
  { value: "normal", label: "Normal" },
  { value: "fast", label: "Fast" },
  { value: "instant", label: "Instant" },
];

const SHORTCUTS = [
  { keys: "Ctrl/Cmd + K", description: "Open command palette" },
  { keys: "Ctrl/Cmd + /", description: "Focus the chat input" },
  { keys: "Esc", description: "Close the open dialog or menu" },
  { keys: "↑ / ↓", description: "Navigate lists (command palette, menus)" },
  { keys: "Enter", description: "Send a chat message / confirm the selection" },
  { keys: "Shift + Enter", description: "Insert a newline in the chat input" },
];

export default function SettingsPage() {
  const { theme, setTheme } = useTheme();
  const [settings, setSettings] = useUserSettings();
  const [mounted, setMounted] = useState(false);

  useEffect(() => setMounted(true), []);

  return (
    <div className="mx-auto flex max-w-2xl flex-col gap-6 p-4 sm:p-6">
      <div>
        <h1 className="font-heading text-display text-foreground">Settings</h1>
        <p className="text-sm text-muted-foreground">Preferences are saved to this browser.</p>
      </div>

      <Card className="gap-3">
        <CardHeader>
          <CardTitle>Appearance</CardTitle>
          <CardDescription>Theme, text size, and layout density.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-5">
          <div className="flex flex-col gap-2">
            <Label>Theme</Label>
            <div className="flex gap-2">
              {THEME_OPTIONS.map(({ value, label, icon: Icon }) => (
                <button
                  key={value}
                  type="button"
                  onClick={() => setTheme(value)}
                  className={cn(
                    "flex flex-1 cursor-pointer flex-col items-center gap-1.5 rounded-lg border p-3 text-xs font-medium transition-colors",
                    mounted && theme === value
                      ? "border-primary bg-primary/5 text-primary"
                      : "border-border text-muted-foreground hover:bg-muted"
                  )}
                >
                  <Icon className="size-4" />
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className="flex flex-col gap-2">
            <Label>Font size</Label>
            <Select value={settings.fontSize} onValueChange={(v) => v && setSettings({ fontSize: v as FontSize })}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {FONT_SIZE_OPTIONS.map((opt) => (
                  <SelectItem key={opt.value} value={opt.value}>
                    {opt.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="flex items-center gap-2">
            <Checkbox
              id="compact-mode"
              checked={settings.compact}
              onCheckedChange={(checked) => setSettings({ compact: checked === true })}
            />
            <Label htmlFor="compact-mode" className="font-normal">
              Compact mode — tighter spacing in tables, the sidebar, and chat
            </Label>
          </div>
        </CardContent>
      </Card>

      <Card className="gap-3">
        <CardHeader>
          <CardTitle>Chat</CardTitle>
          <CardDescription>How conversations look and feel.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-5">
          <div className="flex flex-col gap-2">
            <Label>Chat width</Label>
            <Select value={settings.chatWidth} onValueChange={(v) => v && setSettings({ chatWidth: v as ChatWidth })}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {CHAT_WIDTH_OPTIONS.map((opt) => (
                  <SelectItem key={opt.value} value={opt.value}>
                    {opt.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="flex flex-col gap-2">
            <Label>Streaming speed</Label>
            <Select
              value={settings.streamingSpeed}
              onValueChange={(v) => v && setSettings({ streamingSpeed: v as StreamingSpeed })}
            >
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {STREAMING_SPEED_OPTIONS.map((opt) => (
                  <SelectItem key={opt.value} value={opt.value}>
                    {opt.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <p className="text-xs text-muted-foreground">
              How fast assistant responses reveal themselves as they arrive. &quot;Instant&quot; skips the reveal
              animation entirely.
            </p>
          </div>
        </CardContent>
      </Card>

      <Card className="gap-3">
        <CardHeader>
          <CardTitle>Keyboard shortcuts</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="flex flex-col gap-2">
            {SHORTCUTS.map((shortcut) => (
              <div key={shortcut.keys} className="flex items-center justify-between gap-4 text-sm">
                <span className="text-muted-foreground">{shortcut.description}</span>
                <kbd className="shrink-0 rounded border border-border bg-muted px-1.5 py-0.5 font-mono text-xs text-foreground">
                  {shortcut.keys}
                </kbd>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
