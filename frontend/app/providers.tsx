"use client";

import { QueryClientProvider } from "@tanstack/react-query";
import { ThemeProvider } from "next-themes";
import { useState, type ReactNode } from "react";

import { CommandPalette } from "@/components/command-palette";
import { SettingsEffects } from "@/components/layout/settings-effects";
import { Toaster } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { AuthProvider } from "@/hooks/use-auth";
import { useGlobalKeyboardShortcuts } from "@/hooks/use-keyboard-shortcuts";
import { createQueryClient } from "@/lib/query-client";

function GlobalShortcuts() {
  useGlobalKeyboardShortcuts();
  return null;
}

export function Providers({ children }: { children: ReactNode }) {
  const [queryClient] = useState(createQueryClient);

  return (
    <ThemeProvider attribute="class" defaultTheme="system" enableSystem disableTransitionOnChange>
      <QueryClientProvider client={queryClient}>
        <AuthProvider>
          <TooltipProvider>
            <SettingsEffects />
            <GlobalShortcuts />
            {children}
            <CommandPalette />
            <Toaster position="top-right" />
          </TooltipProvider>
        </AuthProvider>
      </QueryClientProvider>
    </ThemeProvider>
  );
}
