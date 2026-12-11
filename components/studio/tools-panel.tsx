"use client";
import { useState } from "react";
import { ChevronRight, Loader2, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import type { ToolName, Version } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/input";
import { cn } from "@/lib/utils";

const TOOLS: { id: ToolName; label: string; blurb: string }[] = [
  { id: "summary", label: "Professional summary", blurb: "A targeted 3-sentence summary." },
  { id: "headline", label: "Headline generator", blurb: "Five role-aligned headlines." },
  { id: "cover_letter", label: "Cover letter", blurb: "250–320 words, grounded in the resume." },
  { id: "interview_questions", label: "Interview prep", blurb: "12 likely questions + answer strategy." },
  { id: "linkedin_summary", label: "LinkedIn About", blurb: "First-person profile summary." },
  { id: "skills", label: "Skill recommendations", blurb: "Have / partial / learn next." },
  { id: "keywords", label: "Keyword compare", blurb: "Covered vs missing JD keywords." },
  { id: "checklist", label: "Improvement checklist", blurb: "Pre-submission actions for this role." },
  { id: "improve_project", label: "Improve a project", blurb: "STAR rewrite without inventing metrics." },
];

export function ToolsPanel({ version }: { version: Version }) {
  const [active, setActive] = useState<ToolName>("cover_letter");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Record<string, unknown> | null>(null);
  const [extra, setExtra] = useState("");

  const run = async () => {
    setBusy(true);
    setResult(null);
    try {
      const res = await api.runTool({ tool: active, version_id: version.id, extra });
      setResult(res.result);
    } catch (err) {
      toast.error("Tool failed", { description: err instanceof Error ? err.message : "" });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid gap-4 lg:grid-cols-[240px_1fr]">
      <div className="space-y-1">
        {TOOLS.map((t) => (
          <button key={t.id} onClick={() => { setActive(t.id); setResult(null); }}
            className={cn("w-full rounded-lg px-2.5 py-2 text-left transition-colors",
              active === t.id ? "bg-[var(--color-accent)]/10 text-[var(--color-ink)]" : "text-[var(--color-muted)] hover:bg-white/[0.04]")}>
            <span className="flex items-center justify-between text-[12.5px] font-medium">
              {t.label} <ChevronRight className="size-3 opacity-50" />
            </span>
            <span className="mt-0.5 block text-[11px] text-[var(--color-dim)]">{t.blurb}</span>
          </button>
        ))}
      </div>

      <div className="min-w-0">
        <div className="mb-2 flex items-center gap-2">
          <h3 className="text-sm font-semibold">{TOOLS.find((t) => t.id === active)?.label}</h3>
          <Badge tone="outline">DeepSeek</Badge>
        </div>
        <Textarea
          rows={2}
          placeholder="Optional context — e.g. emphasise the payments internship, or name the hiring manager."
          value={extra}
          onChange={(e) => setExtra(e.target.value)}
        />
        <Button size="sm" className="mt-2 gap-2" onClick={run} disabled={busy}>
          {busy ? <Loader2 className="size-3.5 animate-spin" /> : <Sparkles className="size-3.5" />}
          {busy ? "Generating…" : "Generate"}
        </Button>

        {result && (
          <div className="mt-4 rounded-xl border border-[var(--color-line)] bg-[var(--color-panel)]/50 p-4">
            <ResultView data={result} />
            <Button
              size="sm" variant="secondary" className="mt-3"
              onClick={() => { navigator.clipboard.writeText(plain(result)); toast.success("Copied"); }}
            >
              Copy text
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}

function ResultView({ data }: { data: Record<string, unknown> }) {
  return (
    <div className="space-y-3">
      {Object.entries(data).map(([key, value]) => (
        <div key={key}>
          <p className="text-[10.5px] uppercase tracking-wider text-[var(--color-dim)]">{key.replaceAll("_", " ")}</p>
          <div className="mt-1">
            <Value value={value} />
          </div>
        </div>
      ))}
    </div>
  );
}

function Value({ value }: { value: unknown }): React.ReactNode {
  if (value === null || value === undefined) return <span className="text-[12px] text-[var(--color-dim)]">—</span>;
  if (typeof value === "string") {
    return <p className="whitespace-pre-wrap text-[12.5px] leading-relaxed text-[var(--color-ink)]">{value}</p>;
  }
  if (typeof value === "number" || typeof value === "boolean") {
    return <span className="text-[12.5px]">{String(value)}</span>;
  }
  if (Array.isArray(value)) {
    return (
      <ul className="space-y-1.5">
        {value.map((v, i) => (
          <li key={i} className="text-[12.5px] leading-relaxed text-[var(--color-muted)]">
            {typeof v === "string" ? (
              <span className="flex gap-2"><span className="text-[var(--color-dim)]">•</span>{v}</span>
            ) : (
              <div className="rounded-lg border border-[var(--color-line)] p-2">
                <Value value={v} />
              </div>
            )}
          </li>
        ))}
      </ul>
    );
  }
  if (typeof value === "object") {
    return (
      <div className="space-y-2">
        {Object.entries(value as Record<string, unknown>).map(([k, v]) => (
          <div key={k}>
            <p className="text-[11px] font-medium capitalize text-[var(--color-muted)]">{k.replaceAll("_", " ")}</p>
            <Value value={v} />
          </div>
        ))}
      </div>
    );
  }
  return null;
}

function plain(data: Record<string, unknown>, depth = 0): string {
  const pad = "  ".repeat(depth);
  return Object.entries(data)
    .map(([k, v]) => {
      if (v === null || v === undefined) return `${pad}${k}:`;
      if (typeof v === "object") return `${pad}${k}:\n${plain(v as Record<string, unknown>, depth + 1)}`;
      return `${pad}${k}: ${v}`;
    })
    .join("\n");
}
