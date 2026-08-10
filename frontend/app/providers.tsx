"use client";

import { MsalProvider } from "@azure/msal-react";
import { QueryClientProvider } from "@tanstack/react-query";
import { LazyMotion, MotionConfig, domMax } from "framer-motion";
import { ThemeProvider } from "next-themes";
import { useState, type ReactNode } from "react";

import { CommandPalette } from "@/components/command-palette";
import { SettingsEffects } from "@/components/layout/settings-effects";
import { Toaster } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { AuthProvider } from "@/hooks/use-auth";
import { useGlobalKeyboardShortcuts } from "@/hooks/use-keyboard-shortcuts";
import { msalInstance } from "@/lib/msal-config";
import { createQueryClient } from "@/lib/query-client";

function GlobalShortcuts() {
  useGlobalKeyboardShortcuts();
  return null;
}

export function Providers({ children }: { children: ReactNode }) {
  const [queryClient] = useState(createQueryClient);

  return (
    <ThemeProvider attribute="class" defaultTheme="system" enableSystem disableTransitionOnChange>
      {/* Safe to mount even with an unconfigured (empty clientId) instance —
          verified constructing/initializing PublicClientApplication that way
          doesn't throw; only an actual loginPopup()/acquireTokenSilent() call
          would, and the login page never makes one while isMicrosoftLoginConfigured
          is false (see lib/auth-mode.ts). */}
      <MsalProvider instance={msalInstance}>
        <QueryClientProvider client={queryClient}>
          <AuthProvider>
            <TooltipProvider>
              {/* domMax (not the smaller domAnimation bundle) because the nav
                  sidebar / conversation rows / command palette use layoutId
                  shared-element highlights, which need the layout animation
                  features domMax includes and domAnimation doesn't.
                  reducedMotion="user" makes every m and motion component in
                  the app (including the 3 pre-existing motion usages)
                  automatically honor prefers-reduced-motion with no
                  per-component opt-in. */}
              <LazyMotion features={domMax} strict={false}>
                <MotionConfig reducedMotion="user">
                  <SettingsEffects />
                  <GlobalShortcuts />
                  {children}
                  <CommandPalette />
                  <Toaster position="top-right" />
                </MotionConfig>
              </LazyMotion>
            </TooltipProvider>
          </AuthProvider>
        </QueryClientProvider>
      </MsalProvider>
    </ThemeProvider>
  );
}
