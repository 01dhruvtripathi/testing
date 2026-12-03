"use client";
import { AlertOctagon, Check, CircleDashed, Loader2 } from "lucide-react";
import type { Job } from "@/lib/types";
import { Progress } from "@/components/ui/progress";
import { cn } from "@/lib/utils";

export function PipelineProgress({ job, compact = false }: { job: Job; compact?: boolean }) {
  return (
    <div className={cn("panel p-5", compact && "p-4")}>
      <div className="flex items-center justify-between">
        <div>
          <p className="eyebrow">{job.kind === "analysis" ? "Analysing" : "Optimising"}</p>
          <h3 className="mt-1 text-sm font-medium">{job.stage}</h3>
        </div>
        <span className="stat-num text-lg font-semibold text-[var(--color-accent)]">
          {Math.round(job.progress)}%
        </span>
      </div>
      <Progress value={job.progress} className="mt-3" />
      {!compact && (
        <ul className="mt-4 space-y-2">
          {job.stages.map((s) => (
            <li key={s.key} className="flex items-start gap-2.5">
              <span className="mt-0.5">
                {s.status === "done" ? (
                  <Check className="size-3.5 text-[var(--color-accent-2)]" />
                ) : s.status === "running" ? (
                  <Loader2 className="size-3.5 animate-spin text-[var(--color-accent)]" />
                ) : s.status === "failed" ? (
                  <AlertOctagon className="size-3.5 text-[var(--color-danger)]" />
                ) : (
                  <CircleDashed className="size-3.5 text-[var(--color-dim)]" />
                )}
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex items-baseline justify-between gap-2">
                  <span className={cn("text-[12.5px]",
                    s.status === "pending" ? "text-[var(--color-dim)]" : "text-[var(--color-ink)]")}>
                    {s.label}
                  </span>
                  {s.detail && (
                    <span className="truncate text-right text-[10.5px] text-[var(--color-dim)]">{s.detail}</span>
                  )}
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
      {job.error && (
        <p className="mt-3 rounded-lg border border-[var(--color-danger)]/30 bg-[var(--color-danger)]/[0.08] p-2.5 text-[12px] text-[#ffb3b6]">
          {job.error}
        </p>
      )}
    </div>
  );
}
