"use client";
import * as React from "react";
import { cn } from "@/lib/utils";
import { scoreTone } from "@/lib/utils";

export function Progress({ value, className, tone }: { value: number; className?: string; tone?: string }) {
  const v = Math.max(0, Math.min(100, value));
  return (
    <div className={cn("h-1.5 w-full overflow-hidden rounded-full bg-white/[0.06]", className)}>
      <div
        className={cn("h-full rounded-full transition-[width] duration-500", tone ?? "bg-[var(--color-accent)]")}
        style={{ width: `${v}%` }}
      />
    </div>
  );
}

export function ScoreRing({ score, size = 92, label }: { score: number; size?: number; label?: string }) {
  const r = (size - 10) / 2;
  const c = 2 * Math.PI * r;
  const tone = score >= 75 ? "#22d3a6" : score >= 55 ? "#f5b74e" : "#f2646a";
  return (
    <div className="relative inline-flex items-center justify-center" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} stroke="rgba(255,255,255,0.07)" strokeWidth="7" fill="none" />
        <circle
          cx={size / 2} cy={size / 2} r={r} stroke={tone} strokeWidth="7" fill="none"
          strokeDasharray={c} strokeDashoffset={c - (Math.min(100, Math.max(0, score)) / 100) * c}
          strokeLinecap="round" className="transition-all duration-700"
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="stat-num text-xl font-semibold" style={{ color: tone }}>{Math.round(score)}</span>
        {label && <span className="text-[9px] uppercase tracking-wider text-[var(--color-dim)]">{label}</span>}
      </div>
    </div>
  );
}
export { scoreTone };
