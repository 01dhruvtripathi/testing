"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight, FileText, Loader2, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import type { Project } from "@/lib/types";
import { timeAgo } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

export default function ProjectsPage() {
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = () => api.listProjects().then((r) => setProjects(r.items)).catch(() => setProjects([]));
  useEffect(() => { load(); }, []);

  const remove = async (id: string) => {
    if (!confirm("Delete this project and all its resume versions?")) return;
    setBusy(id);
    try {
      await api.deleteProject(id);
      toast.success("Project deleted");
      load();
    } catch (err) {
      toast.error("Delete failed", { description: err instanceof Error ? err.message : "" });
    } finally { setBusy(null); }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="eyebrow">Library</p>
          <h1 className="text-xl font-semibold tracking-tight">Projects</h1>
          <p className="mt-1 text-[13px] text-[var(--color-muted)]">
            Each project pairs one resume with one job description and can hold many tailored versions.
          </p>
        </div>
        <Button asChild>
          <Link href="/studio">New optimisation</Link>
        </Button>
      </div>

      {projects === null ? (
        <div className="panel flex items-center justify-center gap-2 p-14 text-sm text-[var(--color-muted)]">
          <Loader2 className="size-4 animate-spin" /> Loading…
        </div>
      ) : projects.length === 0 ? (
        <Card className="flex flex-col items-center gap-3 p-14 text-center">
          <FileText className="size-6 text-[var(--color-dim)]" />
          <p className="text-sm">No projects yet</p>
          <Button asChild size="sm"><Link href="/studio">Create your first</Link></Button>
        </Card>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {projects.map((p) => (
            <Card key={p.id} className="group flex flex-col p-5">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <h2 className="truncate text-[15px] font-medium">{p.name}</h2>
                  <p className="mt-0.5 text-[11.5px] text-[var(--color-dim)]">updated {timeAgo(p.updated_at)}</p>
                </div>
                <Badge tone="neutral">{p.version_count ?? 0} v</Badge>
              </div>
              <div className="mt-3 space-y-1.5 text-[12px] text-[var(--color-muted)]">
                <p className="truncate"><span className="text-[var(--color-dim)]">Resume:</span> {p.resume_document?.filename || "—"}</p>
                <p className="truncate"><span className="text-[var(--color-dim)]">Job:</span> {p.jd_document?.filename || "—"}</p>
              </div>
              <div className="mt-4 flex items-center gap-2">
                <Button asChild size="sm" variant="secondary" className="gap-1">
                  <Link href={`/studio?project=${p.id}`}>Open <ArrowRight className="size-3" /></Link>
                </Button>
                <Button size="icon" variant="ghost" className="ml-auto text-[var(--color-dim)] hover:text-[var(--color-danger)]"
                  onClick={() => remove(p.id)} disabled={busy === p.id}>
                  {busy === p.id ? <Loader2 className="size-3.5 animate-spin" /> : <Trash2 className="size-3.5" />}
                </Button>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
