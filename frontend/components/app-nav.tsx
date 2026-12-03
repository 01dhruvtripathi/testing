"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { CircleCheck, CircleX, FileStack, Sparkles, Wand2 } from "lucide-react";
import { api } from "@/lib/api";
import type { AtsStatus } from "@/lib/types";
import { cn } from "@/lib/utils";

const links = [
  { href: "/studio", label: "Workspace", icon: Wand2 },
  { href: "/projects", label: "Projects", icon: FileStack },
];

export function AppNav() {
  const pathname = usePathname();
  const [status, setStatus] = useState<AtsStatus | null>(null);

  useEffect(() => {
    api.aiStatus().then(setStatus).catch(() => setStatus(null));
  }, []);

  return (
    <header className="sticky top-0 z-40 border-b border-[var(--color-line)] glass">
      <div className="mx-auto flex h-14 w-full max-w-[1440px] items-center gap-6 px-4 sm:px-6">
        <Link href="/" className="flex shrink-0 items-center gap-2.5">
          <span className="grid size-8 place-items-center rounded-lg bg-gradient-to-br from-[#5b8cff] to-[#22d3a6] text-[#06121a]">
            <Sparkles className="size-4" strokeWidth={2.6} />
          </span>
          <span className="hidden text-[15px] font-semibold tracking-tight sm:block">
            Resume<span className="text-[var(--color-muted)]"> Studio</span>
          </span>
        </Link>

        <nav className="flex min-w-0 items-center gap-1">
          {links.map((l) => {
            const active = pathname === l.href || pathname.startsWith(l.href + "/");
            return (
              <Link
                key={l.href}
                href={l.href}
                className={cn(
                  "flex items-center gap-2 rounded-lg px-3 py-1.5 text-[13px] transition-colors",
                  active
                    ? "bg-white/[0.06] text-[var(--color-ink)]"
                    : "text-[var(--color-muted)] hover:bg-white/[0.04] hover:text-[var(--color-ink)]"
                )}
              >
                <l.icon className="size-3.5" />
                <span className="hidden md:inline">{l.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="ml-auto flex shrink-0 items-center gap-2 sm:gap-3">
          <div className="hidden items-center gap-2 rounded-full border border-[var(--color-line)] bg-[var(--color-panel)] px-3 py-1.5 text-[11px] sm:flex">
            {status?.connected ? (
              <CircleCheck className="size-3.5 text-[var(--color-accent-2)]" />
            ) : (
              <CircleX className="size-3.5 text-[var(--color-danger)]" />
            )}
            <span className="text-[var(--color-muted)]">
              {status?.connected ? "DeepSeek online" : status ? "AI offline" : "Checking…"}
            </span>
            <span className="font-mono text-[10px] text-[var(--color-dim)]">{status?.model ?? ""}</span>
          </div>
          <Link
            href="/studio"
            aria-label="New optimisation"
            className="whitespace-nowrap rounded-lg bg-[var(--color-accent)] px-2.5 py-1.5 text-[13px] font-medium text-white hover:bg-[#6d99ff] sm:px-3"
          >
            <span aria-hidden="true" className="sm:hidden">New</span>
            <span aria-hidden="true" className="hidden sm:inline">New optimisation</span>
          </Link>
        </div>
      </div>
    </header>
  );
}
