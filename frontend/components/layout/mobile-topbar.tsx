"use client";

import { MenuIcon, SparklesIcon } from "lucide-react";
import { useState } from "react";

import { Sidebar } from "@/components/layout/sidebar";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";

export function MobileTopbar() {
  const [open, setOpen] = useState(false);

  return (
    <div className="flex h-14 shrink-0 items-center gap-2 border-b border-border bg-background px-4 md:hidden">
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetTrigger render={<Button variant="ghost" size="icon-sm" aria-label="Open navigation" />}>
          <MenuIcon className="size-5" />
        </SheetTrigger>
        <SheetContent side="left" className="p-0" showCloseButton={false}>
          <SheetTitle className="sr-only">Navigation</SheetTitle>
          <Sidebar mobile onNavigate={() => setOpen(false)} />
        </SheetContent>
      </Sheet>
      <div className="flex size-6 items-center justify-center rounded-full bg-primary text-primary-foreground">
        <SparklesIcon className="size-3" />
      </div>
      <span className="font-heading text-[14px] font-bold text-foreground">Knowledge Assistant</span>
    </div>
  );
}
