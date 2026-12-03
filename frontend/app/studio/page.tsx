"use client";

import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  ArrowRight, BarChart3, Download, FileText, Layers, Loader2, Sparkles, Wand2,
} from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import type {
  AnalysisBundle, AtsStatus, DocumentRecord, Job, Project, ResumeContent, Version, VersionSummary,
} from "@/lib/types";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SourceStep } from "@/components/studio/source-step";
import { AnalysisView } from "@/components/studio/analysis-view";
import { EditorView } from "@/components/studio/editor-view";
import { ExportView } from "@/components/studio/export-view";
import { VersionsView } from "@/components/studio/versions-view";
import { PipelineProgress } from "@/components/studio/pipeline-progress";

type Step = "sources" | "analysis" | "editor" | "export" | "versions";

const STEPS: { id: Step; label: string; icon: typeof FileText }[] = [
  { id: "sources", label: "Sources", icon: FileText },
  { id: "analysis", label: "Analysis", icon: BarChart3 },
  { id: "editor", label: "Editor", icon: Wand2 },
  { id: "export", label: "Export", icon: Download },
  { id: "versions", label: "Versions", icon: Layers },
];

export default function StudioPage() {
  return (
    <Suspense fallback={<div className="panel p-10 text-center text-sm text-[var(--color-muted)]">Loading workspace…</div>}>
      <StudioInner />
    </Suspense>
  );
}

function StudioInner() {
  const params = useSearchParams();
  const initialProject = params.get("project");

  const [step, setStep] = useState<Step>("sources");
  const [project, setProject] = useState<Project | null>(null);
  const [versions, setVersions] = useState<VersionSummary[]>([]);
  const [version, setVersion] = useState<Version | null>(null);
  const [analysis, setAnalysis] = useState<AnalysisBundle | null>(null);
  const [sourceContent, setSourceContent] = useState<ResumeContent | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<AtsStatus | null>(null);
  const [label, setLabel] = useState("");
  const [ready, setReady] = useState(false);
  const esRef = useRef<EventSource | null>(null);

  const loadProject = useCallback(async (id: string) => {
    const p = await api.getProject(id);
    setProject(p);
    setVersions(p.versions || []);
    if (p.analysis && (p.analysis as AnalysisBundle).jd?.title) {
      setAnalysis(p.analysis as AnalysisBundle);
      const saved = (p.analysis as AnalysisBundle & { source?: ResumeContent }).source;
      setSourceContent(saved || null);
    }
    if (p.versions?.[0]) {
      const v = await api.getVersion(p.versions[0].id);
      setVersion(v);
      setAnalysis(v.jd || null);
      setStep((s) => (s === "sources" ? "editor" : s));
    } else {
      setStep((s) => (s === "sources" ? "analysis" : s));
    }
    setReady(true);
  }, []);

  useEffect(() => {
    api.aiStatus().then(setStatus).catch(() => setStatus(null));
    if (initialProject) {
      loadProject(initialProject).catch(() => {
        toast.error("Project not found");
        setReady(true);
      });
    } else {
      setReady(true);
    }
    return () => esRef.current?.close();
  }, [initialProject, loadProject]);

  const watchJob = useCallback(
    (jobId: string, kind: "analysis" | "optimize") => {
      esRef.current?.close();
      const es = new EventSource(api.jobEventsUrl(jobId));
      esRef.current = es;

      const apply = (data: Job) => {
        setJob(data);
        if (data.status === "done") {
          es.close();
          setBusy(false);
          if (kind === "analysis") {
            if (data.result?.bundle) {
              setAnalysis(data.result.bundle);
              setSourceContent(data.result.content || null);
              setStep("analysis");
              const title = data.result.bundle.jd?.title;
              if (title && project) {
                api.updateProject(project.id, { name: `${title}` }).then(setProject).catch(() => null);
              }
            }
            toast.success("Analysis complete", { description: "Review the requirements, gaps and scores." });
          } else {
            const vid = data.result?.version_id;
            if (vid && project) {
              api.getVersion(vid).then((v) => {
                setVersion(v);
                setAnalysis(v.jd || analysis);
                setStep("editor");
                setLabel(v.label);
              });
              api.getProject(project.id).then((p) => { setProject(p); setVersions(p.versions || []); });
            }
            toast.success("Resume optimised", { description: "Every change is waiting for your review." });
          }
        }
        if (data.status === "failed") {
          es.close();
          setBusy(false);
          toast.error("Pipeline failed", { description: data.error || undefined });
        }
      };

      es.addEventListener("progress", (e) => {
        try { apply(JSON.parse((e as MessageEvent).data)); } catch { /* ignore */ }
      });
      es.addEventListener("complete", (e) => {
        try { apply(JSON.parse((e as MessageEvent).data)); } catch { /* ignore */ }
      });
      es.onerror = () => {
        es.close();
        // Fallback: some proxies buffer SSE. Poll until the job reaches a
        // terminal state instead of leaving the UI stuck at the last progress.
        const poll = async (): Promise<void> => {
          try {
            const fresh = await api.getJob(jobId);
            apply(fresh);
            if (fresh.status === "running" || fresh.status === "queued") {
              setTimeout(poll, 2500);
            }
          } catch {
            setTimeout(poll, 5000);
          }
        };
        setTimeout(poll, 1200);
      };
    },
    [project, analysis]
  );

  const ensureProject = async (resume: DocumentRecord, jd: DocumentRecord, supporting: DocumentRecord[]) => {
    if (project) return project;
    const created = await api.createProject({
      name: `${jd.filename?.replace(/\.[^.]+$/, "") || "New optimisation"}`,
      resume_document_id: resume.id,
      jd_document_id: jd.id,
      supporting_document_ids: supporting.map((s) => s.id),
    });
    setProject(created);
    return created;
  };

  const runAnalysis = async (resume: DocumentRecord, jd: DocumentRecord, supporting: DocumentRecord[]) => {
    setBusy(true);
    setVersion(null);
    try {
      const p = await ensureProject(resume, jd, supporting);
      const { job_id } = await api.analyse({
        resume_document_id: resume.id,
        jd_document_id: jd.id,
        supporting_document_ids: supporting.map((s) => s.id),
        project_id: p.id,
      });
      setJob({
        id: job_id, kind: "analysis", status: "queued", stage: "Queued", progress: 0,
        stages: [], result: null, error: null,
      });
      watchJob(job_id, "analysis");
    } catch (err) {
      setBusy(false);
      toast.error("Could not start analysis", { description: err instanceof Error ? err.message : "" });
    }
  };

  const runOptimise = async () => {
    if (!project) {
      toast.error("Create a project first");
      return;
    }
    setBusy(true);
    try {
      const { job_id } = await api.optimise(project.id, {
        label: label || undefined,
        layout: { template: "modern", page_target: 1 },
        analysis: analysis || project.analysis || undefined,
        source: sourceContent || (project.analysis as { source?: unknown } | null)?.source || undefined,
      });
      setJob({
        id: job_id, kind: "optimize", status: "queued", stage: "Queued", progress: 0,
        stages: [], result: null, error: null,
      });
      watchJob(job_id, "optimize");
    } catch (err) {
      setBusy(false);
      toast.error("Could not start optimisation", { description: err instanceof Error ? err.message : "" });
    }
  };

  const openVersion = async (id: string) => {
    try {
      const v = await api.getVersion(id);
      setVersion(v);
      setAnalysis(v.jd || null);
      setStep("editor");
    } catch (err) {
      toast.error("Could not open version", { description: err instanceof Error ? err.message : "" });
    }
  };

  const reset = () => {
    esRef.current?.close();
    setProject(null); setVersion(null); setAnalysis(null); setJob(null); setBusy(false);
    setStep("sources"); setVersions([]); setLabel("");
  };

  const canVisit = (s: Step) => {
    if (s === "sources") return true;
    if (s === "analysis") return Boolean(analysis || job);
    if (s === "editor") return Boolean(version);
    if (s === "export") return Boolean(version);
    if (s === "versions") return Boolean(project);
    return false;
  };

  if (!ready) {
    return <div className="panel flex items-center justify-center gap-2 p-16 text-sm text-[var(--color-muted)]">
      <Loader2 className="size-4 animate-spin" /> Loading workspace…
    </div>;
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-3">
        <div className="min-w-0">
          <p className="eyebrow">Workspace</p>
          <h1 className="truncate text-xl font-semibold tracking-tight">
            {project?.name || "New optimisation"}
          </h1>
        </div>
        <div className="ml-auto flex flex-wrap items-center gap-2">
          {version && (
            <>
              <Badge tone="accent">ATS {version.scores?.ats ?? "—"}</Badge>
              <Badge tone="neutral">Match {version.scores?.match ?? "—"}</Badge>
              <Badge tone="neutral">Recruiter {version.scores?.recruiter ?? "—"}</Badge>
            </>
          )}
          {status && (
            <Badge tone={status.connected ? "success" : "danger"}>
              {status.connected ? "DeepSeek online" : "AI offline"}
            </Badge>
          )}
          <Button variant="ghost" size="sm" onClick={reset}>New</Button>
        </div>
      </div>

      <nav className="flex flex-wrap items-center gap-1 rounded-xl border border-[var(--color-line)] bg-[var(--color-panel)]/70 p-1">
        {STEPS.map((s, i) => {
          const active = step === s.id;
          const enabled = canVisit(s.id);
          return (
            <div key={s.id} className="flex items-center">
              <button
                onClick={() => enabled && setStep(s.id)}
                disabled={!enabled}
                className={cn(
                  "flex items-center gap-2 rounded-lg px-3 py-1.5 text-[12.5px] transition-colors",
                  active ? "bg-[var(--color-panel-2)] text-[var(--color-ink)]"
                    : enabled ? "text-[var(--color-muted)] hover:text-[var(--color-ink)]"
                    : "text-[var(--color-dim)]/60"
                )}
              >
                <span className={cn("grid size-5 place-items-center rounded-md text-[10px]",
                  active ? "bg-[var(--color-accent)] text-white" : "bg-white/[0.05]")}>
                  {i + 1}
                </span>
                <s.icon className="size-3.5" />
                {s.label}
              </button>
              {i < STEPS.length - 1 && <span className="mx-0.5 text-[var(--color-dim)]">/</span>}
            </div>
          );
        })}
        {version && (
          <div className="ml-auto flex items-center gap-2 pr-1">
            <Input
              value={label || version.label}
              onChange={(e) => setLabel(e.target.value)}
              onBlur={async () => {
                if (label && label !== version.label) {
                  try {
                    const v = await api.patchVersion(version.id, { label });
                    setVersion(v);
                    api.getProject(version.project_id).then((p) => { setProject(p); setVersions(p.versions || []); });
                    toast.success("Version renamed");
                  } catch { toast.error("Rename failed"); }
                }
              }}
              className="h-8 w-52 text-[12px]"
            />
          </div>
        )}
      </nav>

      {job && (job.status === "running" || job.status === "queued" || job.status === "failed") && (
        <PipelineProgress job={job} compact={job.kind === "optimize"} />
      )}

      {step === "sources" && (
        <SourceStep onAnalyse={runAnalysis} busy={busy} />
      )}

      {step === "analysis" && (
        <div className="space-y-4">
          {analysis ? (
            <>
              <AnalysisView bundle={analysis} full={Boolean(version)} />
              <div className="panel flex flex-wrap items-center gap-3 p-4">
                <div>
                  <p className="text-[13px] font-medium">Ready to write the tailored version</p>
                  <p className="text-[11.5px] text-[var(--color-muted)]">
                    Nine stages already ran. Writing adds the content rewrite, ATS pass and final QC.
                  </p>
                </div>
                <Button className="ml-auto gap-2" onClick={runOptimise} disabled={busy}>
                  {busy ? <Loader2 className="size-4 animate-spin" /> : <Sparkles className="size-4" />}
                  {version ? "Generate another version" : "Generate optimised resume"}
                </Button>
              </div>
            </>
          ) : (
            <div className="panel p-8 text-center">
              <p className="text-sm text-[var(--color-muted)]">No analysis yet for this project.</p>
              <Button variant="secondary" size="sm" className="mt-3" onClick={() => setStep("sources")}>
                Choose documents <ArrowRight className="size-3.5" />
              </Button>
            </div>
          )}
        </div>
      )}

      {step === "editor" && version && (
        <EditorView
          version={version}
          onVersionChange={(v) => { setVersion(v); setAnalysis(v.jd || analysis); }}
          onSaved={(v) => { setVersion(v); setAnalysis(v.jd || analysis); }}
        />
      )}

      {step === "export" && version && <ExportView version={version} />}

      {step === "versions" && project && (
        <VersionsView
          project={project}
          versions={versions}
          activeVersion={version}
          onOpen={openVersion}
          onRefresh={() => api.getProject(project.id).then((p) => { setProject(p); setVersions(p.versions || []); })}
        />
      )}

      {step === "editor" && !version && (
        <div className="panel p-8 text-center text-sm text-[var(--color-muted)]">
          Generate a version first.
        </div>
      )}
    </div>
  );
}
