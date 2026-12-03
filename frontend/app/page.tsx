"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  ArrowRight, BadgeCheck, BrainCircuit, FileCheck2, FileText, GitCompareArrows,
  Layers, ScanSearch, ShieldCheck, Sparkles, Wand2,
} from "lucide-react";
import { api } from "@/lib/api";
import type { AtsStatus, Project } from "@/lib/types";
import { timeAgo } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

const stages = [
  { icon: FileText, title: "Resume parser", text: "Structures every section from PDF, DOCX, LaTeX or text." },
  { icon: ScanSearch, title: "JD intelligence", text: "Separates mandatory requirements from nice-to-haves and infers hidden expectations." },
  { icon: GitCompareArrows, title: "Matching engine", text: "Scores each requirement against evidence you actually have." },
  { icon: BrainCircuit, title: "Gap analysis", text: "Finds weak bullets, duplicates and unproven claims before a recruiter does." },
  { icon: Layers, title: "Strategist", text: "Chooses section order, page budget and positioning for the role." },
  { icon: Wand2, title: "Content writer", text: "Rewrites with STAR/XYZ structure, never inventing metrics or experience." },
  { icon: BadgeCheck, title: "ATS optimiser", text: "Keyword placement, headings and formatting scored with an explainable model." },
  { icon: ShieldCheck, title: "Recruiter + QC", text: "Hiring-manager review and a factuality gate before anything is exported." },
];

export default function HomePage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [status, setStatus] = useState<AtsStatus | null>(null);

  useEffect(() => {
    api.listProjects().then((r) => setProjects(r.items)).catch(() => setProjects([]));
    api.aiStatus().then(setStatus).catch(() => setStatus(null));
  }, []);

  return (
    <div className="space-y-16">
      <section className="relative overflow-hidden rounded-3xl border border-[var(--color-line)] px-6 py-14 sm:px-12 sm:py-20">
        <div className="pointer-events-none absolute inset-0 opacity-60 [background:radial-gradient(600px_300px_at_20%_0%,rgba(91,140,255,.25),transparent_70%),radial-gradient(500px_260px_at_85%_20%,rgba(34,211,166,.14),transparent_70%)]" />
        <div className="relative max-w-3xl">
          <div className="mb-5 inline-flex items-center gap-2 rounded-full border border-[var(--color-line)] bg-[rgba(10,15,24,.7)] px-3 py-1 text-[11px] text-[var(--color-muted)]">
            <span className="pulse-dot inline-block size-1.5 rounded-full bg-[var(--color-accent-2)]" />
            DeepSeek reasoning · {status?.model ?? "deepseek-v4.1-flash"}
            {status && !status.connected && (
              <span className="text-[var(--color-danger)]">· provider unreachable</span>
            )}
          </div>
          <h1 className="text-balance text-4xl font-semibold leading-[1.05] tracking-tight sm:text-6xl">
            A resume written for{" "}
            <span className="bg-gradient-to-r from-[#9db9ff] via-[#5b8cff] to-[#22d3a6] bg-clip-text text-transparent">
              this job
            </span>
            , not for everyone.
          </h1>
          <p className="mt-5 max-w-2xl text-[15px] leading-relaxed text-[var(--color-muted)]">
            Nine reasoning stages read the job description, audit your real experience, and rewrite
            the resume with evidence — never invented metrics. Review every change, edit by section,
            export to PDF, DOCX or LaTeX.
          </p>
          <div className="mt-8 flex flex-wrap items-center gap-3">
            <Button asChild size="lg" className="gap-2">
              <Link href="/studio">
                Start an optimisation <ArrowRight className="size-4" />
              </Link>
            </Button>
            <Button asChild variant="outline" size="lg">
              <Link href="/projects">Browse projects</Link>
            </Button>
            <span className="text-xs text-[var(--color-dim)]">
              API key stays on the backend · uploads deletable
            </span>
          </div>
        </div>
      </section>

      <section>
        <div className="mb-5 flex items-end justify-between">
          <div>
            <p className="eyebrow">Recent work</p>
            <h2 className="mt-1 text-xl font-semibold tracking-tight">Projects &amp; resume versions</h2>
          </div>
          <Link href="/projects" className="text-[13px] text-[var(--color-muted)] hover:text-white">
            View all →
          </Link>
        </div>
        {projects.length === 0 ? (
          <Card className="flex flex-col items-center justify-center gap-3 px-6 py-14 text-center">
            <span className="grid size-11 place-items-center rounded-2xl bg-white/[0.04]">
              <FileText className="size-5 text-[var(--color-muted)]" />
            </span>
            <p className="text-sm font-medium">No projects yet</p>
            <p className="max-w-sm text-[13px] text-[var(--color-muted)]">
              Upload a resume and a job description to create your first tailored version.
            </p>
            <Button asChild size="sm" className="mt-1">
              <Link href="/studio">Create project</Link>
            </Button>
          </Card>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {projects.slice(0, 6).map((p) => (
              <Link key={p.id} href={`/studio?project=${p.id}`}>
                <Card className="group h-full p-5 transition-colors hover:border-[#2b3a52]">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <p className="text-[13px] text-[var(--color-dim)]">{timeAgo(p.updated_at)}</p>
                      <h3 className="mt-1 line-clamp-2 text-[15px] font-medium">{p.name}</h3>
                    </div>
                    <Badge tone="neutral">{p.version_count ?? 0} versions</Badge>
                  </div>
                  <p className="mt-3 line-clamp-2 text-[12.5px] leading-relaxed text-[var(--color-muted)]">
                    {p.jd_document?.preview?.slice(0, 140) || "Job description attached"}
                  </p>
                  <div className="mt-4 flex items-center gap-1.5 text-[12px] text-[var(--color-accent)] opacity-0 transition-opacity group-hover:opacity-100">
                    Open workspace <ArrowRight className="size-3.5" />
                  </div>
                </Card>
              </Link>
            ))}
          </div>
        )}
      </section>

      <section>
        <p className="eyebrow">How it works</p>
        <h2 className="mt-1 text-xl font-semibold tracking-tight">Eight AI passes, one honest resume</h2>
        <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {stages.map((s, i) => (
            <Card key={s.title} className="p-4">
              <div className="flex items-center justify-between">
                <s.icon className="size-4 text-[var(--color-accent)]" />
                <span className="font-mono text-[10px] text-[var(--color-dim)]">0{i + 1}</span>
              </div>
              <h3 className="mt-3 text-[13.5px] font-medium">{s.title}</h3>
              <p className="mt-1 text-[12px] leading-relaxed text-[var(--color-muted)]">{s.text}</p>
            </Card>
          ))}
        </div>
      </section>

      <section className="grid gap-4 lg:grid-cols-3">
        {[
          { icon: FileCheck2, title: "Grounded rewriting", text: "Every change carries rationale + the source fact behind it. A final gate flags anything unsupported." },
          { icon: GitCompareArrows, title: "Original vs optimised", text: "Side-by-side diff with accept/reject per suggestion, manual edits and full version history." },
          { icon: Sparkles, title: "Exports that compile", text: "Single-column PDF, real DOCX paragraphs and clean LaTeX you can keep editing." },
        ].map((f) => (
          <Card key={f.title} className="p-5">
            <f.icon className="size-4 text-[var(--color-accent-2)]" />
            <h3 className="mt-3 text-sm font-medium">{f.title}</h3>
            <p className="mt-1.5 text-[12.5px] leading-relaxed text-[var(--color-muted)]">{f.text}</p>
          </Card>
        ))}
      </section>
    </div>
  );
}
