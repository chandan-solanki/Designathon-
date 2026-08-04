"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { useAuth } from "@/hooks/use-auth";
import { isAdmin } from "@/types/auth";

// Dashboard, Documents, and Audit log surface org-wide activity (all
// documents, all users' sessions) rather than the caller's own ACL-scoped
// view — restrict them to the Admin group. This is a UI-level gate only;
// the underlying data endpoints aren't group-scoped, matching every other
// frontend-only constraint this sprint operates under.
export function AdminGuard({ children }: { children: React.ReactNode }) {
  const { user, isLoading } = useAuth();
  const router = useRouter();
  const allowed = isAdmin(user);

  useEffect(() => {
    if (!isLoading && !allowed) {
      router.replace("/chat");
    }
  }, [isLoading, allowed, router]);

  if (isLoading || !allowed) {
    return (
      <div className="flex h-full items-center justify-center">
        <div className="size-6 animate-spin rounded-full border-2 border-muted border-t-primary" />
      </div>
    );
  }

  return <>{children}</>;
}
