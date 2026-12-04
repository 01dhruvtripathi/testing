"use client";
import * as React from "react";
import { ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";

export function Select({
  value, onChange, options, className, placeholder,
}: {
  value: string; onChange: (v: string) => void;
  options: { value: string; label: string }[]; className?: string; placeholder?: string;
}) {
  return (
    <div className={cn("relative", className)}>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="h-10 w-full appearance-none rounded-xl border border-[var(--color-line)] bg-[var(--color-panel)] pl-3 pr-9 text-sm focus-ring"
      >
        {placeholder && <option value="">{placeholder}</option>}
        {options.map((o) => (
          <option key={o.value} value={o.value} className="bg-[var(--color-panel)]">
            {o.label}
          </option>
        ))}
      </select>
      <ChevronDown className="pointer-events-none absolute right-3 top-1/2 size-4 -translate-y-1/2 text-[var(--color-dim)]" />
    </div>
  );
}
