"use client";
import * as React from "react";
import * as SwitchPrimitive from "@radix-ui/react-switch";
import { cn } from "@/lib/utils";

export function Switch({ checked, onCheckedChange, className }: {
  checked: boolean; onCheckedChange: (v: boolean) => void; className?: string;
}) {
  return (
    <SwitchPrimitive.Root
      checked={checked} onCheckedChange={onCheckedChange}
      className={cn(
        "inline-flex h-5 w-9 shrink-0 items-center rounded-full border border-[var(--color-line)] transition-colors",
        "data-[state=checked]:bg-[var(--color-accent)] data-[state=unchecked]:bg-white/10 focus-ring",
        className
      )}
    >
      <SwitchPrimitive.Thumb className="block size-3.5 translate-x-0.5 rounded-full bg-white transition-transform data-[state=checked]:translate-x-[18px]" />
    </SwitchPrimitive.Root>
  );
}
