"use client";

import { motion } from "framer-motion";
import { CheckIcon, SparklesIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { useAuth } from "@/hooks/use-auth";
import { DEMO_PERSONAS } from "@/types/auth";

export default function LoginPage() {
  const { login, isAuthenticated, isLoading } = useAuth();
  const router = useRouter();
  const [pendingEmail, setPendingEmail] = useState<string | null>(null);

  useEffect(() => {
    if (!isLoading && isAuthenticated) {
      router.replace("/dashboard");
    }
  }, [isLoading, isAuthenticated, router]);

  async function handleSelect(email: string) {
    setPendingEmail(email);
    try {
      await login(email);
      router.replace("/dashboard");
    } catch {
      toast.error("Couldn't sign in", {
        description: "That demo account isn't recognized by the backend.",
      });
      setPendingEmail(null);
    }
  }

  return (
    <div className="flex min-h-dvh flex-col items-center justify-center gap-10 bg-background px-4 py-16">
      <div className="flex flex-col items-center gap-3 text-center">
        <div className="flex size-11 items-center justify-center rounded-xl bg-primary text-primary-foreground">
          <SparklesIcon className="size-5" />
        </div>
        <h1 className="font-heading text-xl font-semibold text-foreground">Enterprise RAG Knowledge Assistant</h1>
        <p className="max-w-sm text-sm text-muted-foreground">
          Choose a demo account to sign in. Each persona has different document access, so answers and
          citations differ by who you&apos;re signed in as.
        </p>
      </div>

      <div className="grid w-full max-w-3xl grid-cols-1 gap-4 sm:grid-cols-2">
        {DEMO_PERSONAS.map((persona, index) => {
          const isPending = pendingEmail === persona.email;
          const disabled = pendingEmail !== null;
          return (
            <motion.div
              key={persona.email}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: index * 0.05, duration: 0.2 }}
            >
              <Card
                role="button"
                tabIndex={disabled ? -1 : 0}
                aria-disabled={disabled}
                onClick={() => !disabled && handleSelect(persona.email)}
                onKeyDown={(e) => {
                  if (!disabled && (e.key === "Enter" || e.key === " ")) handleSelect(persona.email);
                }}
                className={`flex flex-row items-start gap-3 p-4 transition-colors ${
                  disabled ? "cursor-default opacity-60" : "cursor-pointer hover:border-primary/50"
                } ${isPending ? "border-primary opacity-100" : ""}`}
              >
                <Avatar size="lg">
                  <AvatarFallback>{persona.displayName.slice(0, 2).toUpperCase()}</AvatarFallback>
                </Avatar>
                <div className="flex min-w-0 flex-1 flex-col gap-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-foreground">{persona.displayName}</span>
                    {isPending && (
                      <div className="size-4 shrink-0 animate-spin rounded-full border-2 border-muted border-t-primary" />
                    )}
                  </div>
                  <span className="truncate text-sm text-muted-foreground">{persona.email}</span>
                  <div className="mt-1 flex flex-wrap gap-1.5">
                    {persona.groups.map((group) => (
                      <Badge key={group} variant="secondary">
                        {group}
                      </Badge>
                    ))}
                  </div>
                </div>
              </Card>
            </motion.div>
          );
        })}
      </div>

      <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
        <CheckIcon className="size-3.5" />
        No password needed — this is a local dev-login for demoing access control.
      </p>
    </div>
  );
}
