"use client";
import { useState } from "react";
import { Copy, History, Loader2, Plus, Trash2, Undo2 } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import type { Project, Version, VersionSummary } from "@/lib/types";
import { timeAgo } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

export function VersionsView({
  project, versions, activeVersion, onOpen, onRefresh,
}: {
  project: Project;
  versions: VersionSummary[];
  activeVersion: Version | null;
  onOpen: (id: string) => void;
  onRefresh: () => void;
}) {
  const [busy, setBusy] = useState<string | null>(null);

  const duplicate = async (id: string) => {
    setBusy(id);
    try {
      const v = await api.duplicateVersion(id, "Role variant");
      toast.success("Version duplicated", { description: "Edit it independently for another role." });
      onRefresh();
      onOpen(v.id);
    } catch (err) {
      toast.error("Duplicate failed", { description: err instanceof Error ? err.message : "" });
    } finally { setBusy(null); }
  };

  const remove = async (id: string) => {
    if (!confirm("Delete this version? This cannot be undone.")) return;
    setBusy(id);
    try {
      await api.deleteVersion(id);
      toast.success("Version deleted");
      onRefresh();
    } catch (err) {
      toast.error("Delete failed", { description: err instanceof Error ? err.message : "" });
    } finally { setBusy(null); }
  };

  const restore = async (index: number) => {
    if (!activeVersion) return;
    setBusy(activeVersion.id);
    try {
      const v = await api.restoreVersion(activeVersion.id, index);
      toast.success("Version restored from history");
      onOpen(v.id);
    } catch (err) {
      toast.error("Restore failed", { description: err instanceof Error ? err.message : "" });
    } finally { setBusy(null); }
  };

  return (
    <div className="grid gap-4 lg:grid-cols-[1.4fr_1fr]">
      <section className="panel p-5">
        <div className="mb-3 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold">Resume versions</h2>
            <p className="text-[11.5px] text-[var(--color-muted)]">Each version keeps its own job description and edits.</p>
          </div>
          <Badge tone="neutral">{versions.length}</Badge>
        </div>
        <ul className="space-y-2">
          {versions.map((v) => (
            <li key={v.id}
              className="flex flex-wrap items-center gap-3 rounded-xl border border-[var(--color-line)] bg-[var(--color-panel)]/50 p-3">
              <button className="min-w-0 flex-1 text-left" onClick={() => onOpen(v.id)}>
                <p className="truncate text-[13px] font-medium">{v.label}</p>
                <p className="mt-0.5 text-[11px] text-[var(--color-dim)]">
                  {v.template} · updated {timeAgo(v.updated_at)}
                </p>
              </button>
              <div className="flex items-center gap-1.5">
                <Badge tone="accent">ATS {v.scores?.ats ?? "—"}</Badge>
                <Badge tone="neutral">Match {v.scores?.match ?? "—"}</Badge>
              </div>
              <div className="flex items-center gap-1">
                <Button size="icon" variant="ghost" title="Duplicate" onClick={() => duplicate(v.id)} disabled={busy === v.id}>
                  {busy === v.id ? <Loader2 className="size-3.5 animate-spin" /> : <Copy className="size-3.5" />}
                </Button>
                <Button size="icon" variant="ghost" title="Delete" onClick={() => remove(v.id)} disabled={busy === v.id}>
                  <Trash2 className="size-3.5" />
                </Button>
                <Button size="sm" variant="secondary" onClick={() => onOpen(v.id)}>Open</Button>
              </div>
            </li>
          ))}
          {versions.length === 0 && (
            <li className="rounded-xl border border-dashed border-[var(--color-line)] p-6 text-center text-[12.5px] text-[var(--color-muted)]">
              No versions yet. Run the optimisation from the Analysis tab.
            </li>
          )}
        </ul>
        <p className="mt-3 text-[11.5px] text-[var(--color-muted)]">
          Tip: duplicate a version to target the same profile at a different role, then regenerate the summary and reorder skills.
        </p>
      </section>

      <section className="panel p-5">
        <div className="flex items-center gap-2">
          <History className="size-4 text-[var(--color-muted)]" />
          <h2 className="text-sm font-semibold">History</h2>
          {activeVersion && <Badge tone="outline">{activeVersion.label}</Badge>}
        </div>
        {!activeVersion ? (
          <p className="mt-3 text-[12.5px] text-[var(--color-muted)]">Open a version to see its edit history.</p>
        ) : (
          <ol className="mt-3 space-y-2">
            {(activeVersion.history || []).slice().reverse().map((h, i) => {
              const index = (activeVersion.history?.length || 0) - 1 - i;
              return (
                <li key={index} className="flex items-start gap-2 rounded-lg border border-[var(--color-line)] bg-[var(--color-panel)]/50 p-2.5">
                  <div className="min-w-0 flex-1">
                    <p className="text-[12px] font-medium capitalize">{h.kind}</p>
                    <p className="truncate text-[11px] text-[var(--color-dim)]">{h.note || "—"}</p>
                    <p className="text-[10.5px] text-[var(--color-dim)]">{new Date(h.at * 1000).toLocaleString()}</p>
                  </div>
                  <Button size="sm" variant="ghost" className="h-7 text-[11px]" onClick={() => restore(index)} disabled={busy !== null}>
                    <Undo2 className="size-3" /> Restore
                  </Button>
                </li>
              );
            })}
            {(activeVersion.history || []).length === 0 && (
              <li className="text-[12px] text-[var(--color-dim)]">No edits yet.</li>
            )}
          </ol>
        )}
        {project.versions && (
          <Button size="sm" variant="secondary" className="mt-4 w-full gap-2"
            onClick={() => onOpen(project.versions![0]?.id || "")} disabled={!project.versions?.[0]}>
            <Plus className="size-3.5" /> Open latest version
          </Button>
        )}
      </section>
    </div>
  );
}
