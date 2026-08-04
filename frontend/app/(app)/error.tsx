"use client";

import { useEffect } from "react";

import { ErrorState } from "@/components/ui/error-state";
import { classifyError } from "@/lib/error-utils";

export default function AppSegmentError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  const info = classifyError(error);

  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <div className="flex h-full min-h-[60vh] items-center justify-center p-6">
      <ErrorState
        error={error}
        title={info.kind === "network" ? "Backend unavailable" : info.title}
        message={
          info.kind === "network"
            ? "The app can't reach the API server right now. Make sure the backend is running, then retry."
            : info.message
        }
        onRetry={reset}
        className="w-full max-w-md"
      />
    </div>
  );
}
