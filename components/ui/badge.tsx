import * as React from "react";
import { cn } from "@/lib/utils";

type Tone = "neutral" | "accent" | "success" | "warn" | "danger" | "outline";

const tones: Record<Tone, string> = {
  neutral: "bg-white/5 text-[var(--color-muted)] border-white/10",
  accent: "bg-[var(--color-accent)]/12 text-[#9db9ff] border-[var(--color-accent)]/25",
  success: "bg-[var(--color-accent-2)]/12 text-[#7ee8c8] border-[var(--color-accent-2)]/25",
  warn: "bg-[var(--color-warn)]/12 text-[#f7cd7f] border-[var(--color-warn)]/25",
  danger: "bg-[var(--color-danger)]/12 text-[#ff9ea2] border-[var(--color-danger)]/25",
  outline: "bg-transparent text-[var(--color-muted)] border-[var(--color-line)]",
};

export function Badge({
  tone = "neutral",
  className,
  ...props
}: React.HTMLAttributes<HTMLSpanElement> & { tone?: Tone }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium leading-5",
        tones[tone],
        className
      )}
      {...props}
    />
  );
}
