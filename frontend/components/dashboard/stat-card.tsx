"use client";

import { animate, motion, useMotionValue, useTransform } from "framer-motion";
import type { LucideIcon } from "lucide-react";
import { memo, useEffect } from "react";

import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

function AnimatedNumber({ value }: { value: number }) {
  const motionValue = useMotionValue(0);
  const display = useTransform(motionValue, (v) => Math.round(v).toLocaleString());

  useEffect(() => {
    const controls = animate(motionValue, value, { duration: 0.6, ease: "easeOut" });
    return controls.stop;
  }, [value, motionValue]);

  return <motion.span>{display}</motion.span>;
}

export const StatCard = memo(function StatCard({
  label,
  value,
  icon: Icon,
  isLoading,
}: {
  label: string;
  value: number | string;
  icon: LucideIcon;
  isLoading?: boolean;
}) {
  return (
    <Card className="flex-row items-center gap-4 p-4 transition-shadow hover:shadow-sm">
      <div className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
        <Icon className="size-5" />
      </div>
      <div className="flex flex-col gap-0.5">
        <span className="text-xs text-muted-foreground">{label}</span>
        {isLoading ? (
          <Skeleton className="h-6 w-12" />
        ) : (
          <span className="font-heading text-xl font-semibold text-foreground">
            {typeof value === "number" ? <AnimatedNumber value={value} /> : value}
          </span>
        )}
      </div>
    </Card>
  );
});
