"use client";
import { useEffect, useMemo, useState } from "react";
import {
  Check, ChevronDown, Download, FileCode2, Loader2, Pencil, RotateCcw, Sparkles,
  SlidersHorizontal, Undo2, Wand2, X,
} from "lucide-react";
import { toast } from "sonner";
import { api, downloadExport, streamText } from "@/lib/api";
import type { Layout, ResumeChange, ResumeContent, Version } from "@/lib/types";
import { DEFAULT_LAYOUT, TEMPLATES } from "@/lib/resume-utils";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Slider } from "@/components/ui/slider";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ResumePreview } from "./resume-preview";
import { ToolsPanel } from "./tools-panel";

type Props = {
  version: Version;
  onVersionChange: (v: Version) => void;
  onSaved: (v: Version) => void;
};

export function EditorView({ version, onVersionChange, onSaved }: Props) {
  const [tab, setTab] = useState("changes");
  const [draft, setDraft] = useState<ResumeContent>(version.content);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [layout, setLayout] = useState<Layout>({ ...DEFAULT_LAYOUT, ...(version.layout || {}) });
  const [explain, setExplain] = useState<Record<string, string>>({});
  const [explaining, setExplaining] = useState<string | null>(null);
  const [regenOpen, setRegenOpen] = useState(false);
  const [regenSection, setRegenSection] = useState("summary");
  const [regenNote, setRegenNote] = useState("");
  const [regenBusy, setRegenBusy] = useState(false);

  useEffect(() => {
    setDraft(version.content);
    setLayout({ ...DEFAULT_LAYOUT, ...(version.layout || {}) });
    setDirty(false);
  }, [version.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const changes = version.changes || [];
  const pending = changes.filter((c) => c.status === "pending");
  const accepted = changes.filter((c) => c.status === "accepted");
  const rejected = changes.filter((c) => c.status === "rejected");

  const previewContent = dirty ? draft : version.content;

  const handleDecision = async (change: ResumeChange, action: "accept" | "reject") => {
    try {
      const updated = await api.changeAction(version.id, change.id, action);
      onVersionChange(updated);
      toast.success(action === "accept" ? "Suggestion accepted" : "Reverted to the original wording");
    } catch (err) {
      toast.error("Could not apply change", { description: err instanceof Error ? err.message : "" });
    }
  };

  const handleExplain = async (change: ResumeChange) => {
    if (explain[change.id]) {
      setExplain((e) => ({ ...e, [change.id]: "" }));
      return;
    }
    setExplaining(change.id);
    setExplain((e) => ({ ...e, [change.id]: "" }));
    try {
      await streamText("/ai/explain/stream", { version_id: version.id, change_id: change.id }, (chunk) => {
        setExplain((e) => ({ ...e, [change.id]: (e[change.id] || "") + chunk }));
      });
    } catch (err) {
      setExplain((e) => ({ ...e, [change.id]: `Explanation unavailable: ${err instanceof Error ? err.message : ""}` }));
    } finally {
      setExplaining(null);
    }
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      const updated = await api.patchVersion(version.id, { content: draft });
      onSaved(updated);
      setDirty(false);
      toast.success("Resume saved", { description: "A history snapshot was created." });
    } catch (err) {
      toast.error("Save failed", { description: err instanceof Error ? err.message : "" });
    } finally {
      setSaving(false);
    }
  };

  const applyLayout = async (next: Partial<Layout>) => {
    const merged = { ...layout, ...next };
    setLayout(merged);
    try {
      const updated = await api.updateLayout(version.id, merged as unknown as Record<string, unknown>);
      onVersionChange(updated);
    } catch (err) {
      toast.error("Layout update failed", { description: err instanceof Error ? err.message : "" });
    }
  };

  const regenerate = async () => {
    setRegenBusy(true);
    try {
      const updated = await api.regenerate(version.id, regenSection, regenNote);
      onVersionChange(updated);
      setRegenOpen(false);
      setRegenNote("");
      toast.success("Section regenerated", { description: "Review the new wording in Changes." });
    } catch (err) {
      toast.error("Regeneration failed", { description: err instanceof Error ? err.message : "" });
    } finally {
      setRegenBusy(false);
    }
  };

  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(300px,360px)_minmax(0,1fr)_minmax(360px,480px)]">
      {/* Suggestions rail */}
      <aside className="panel flex max-h-[calc(100vh-9rem)] flex-col overflow-hidden">
        <div className="border-b border-[var(--color-line)] p-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">Suggestion review</h2>
            <Badge tone="accent">{pending.length} pending</Badge>
          </div>
          <p className="mt-1 text-[11.5px] leading-relaxed text-[var(--color-muted)]">
            Every edit below is already applied. Reject any you disagree with to restore the original.
          </p>
          <div className="mt-2 flex gap-1.5 text-[10.5px] text-[var(--color-dim)]">
            <span>{accepted.length} accepted</span>·<span>{rejected.length} reverted</span>·<span>{changes.length} total</span>
          </div>
        </div>
        <div className="flex-1 space-y-2 overflow-y-auto p-3">
          {changes.map((c) => (
            <ChangeCard
              key={c.id}
              change={c}
              explanation={explain[c.id]}
              explaining={explaining === c.id}
              onDecision={handleDecision}
              onExplain={handleExplain}
            />
          ))}
          {changes.length === 0 && (
            <p className="p-3 text-[12.5px] text-[var(--color-dim)]">
              No tracked changes — the writer only adjusted formatting.
            </p>
          )}
        </div>
        <div className="border-t border-[var(--color-line)] p-3">
          <Button variant="secondary" className="w-full gap-2" onClick={() => setRegenOpen((v) => !v)}>
            <Wand2 className="size-3.5" /> Regenerate a section
          </Button>
          {regenOpen && (
            <div className="mt-3 space-y-2">
              <Select
                value={regenSection}
                onChange={setRegenSection}
                options={["summary", "headline", "skills", "experience", "projects", "education", "certifications"]
                  .map((s) => ({ value: s, label: s[0].toUpperCase() + s.slice(1) }))}
              />
              <Textarea
                rows={2} placeholder="Instruction (optional): e.g. lead with payments reliability"
                value={regenNote} onChange={(e) => setRegenNote(e.target.value)}
              />
              <Button size="sm" className="w-full gap-2" disabled={regenBusy} onClick={regenerate}>
                {regenBusy ? <Loader2 className="size-3.5 animate-spin" /> : <Sparkles className="size-3.5" />}
                {regenBusy ? "Regenerating…" : "Regenerate"}
              </Button>
            </div>
          )}
        </div>
      </aside>

      {/* Editor */}
      <section className="panel min-h-[560px] overflow-hidden">
        <Tabs value={tab} onValueChange={setTab}>
          <div className="flex flex-wrap items-center gap-2 border-b border-[var(--color-line)] p-3">
            <TabsList>
              <TabsTrigger value="changes"><Sparkles className="mr-1 size-3.5" />Changes</TabsTrigger>
              <TabsTrigger value="edit"><Pencil className="mr-1 size-3.5" />Edit</TabsTrigger>
              <TabsTrigger value="layout"><SlidersHorizontal className="mr-1 size-3.5" />Layout</TabsTrigger>
              <TabsTrigger value="tools"><Wand2 className="mr-1 size-3.5" />AI tools</TabsTrigger>
            </TabsList>
            <div className="ml-auto flex items-center gap-2">
              {dirty && (
                <>
                  <Button size="sm" variant="ghost" onClick={() => { setDraft(version.content); setDirty(false); }}>
                    <RotateCcw className="size-3.5" /> Discard
                  </Button>
                  <Button size="sm" onClick={handleSave} disabled={saving}>
                    {saving ? <Loader2 className="size-3.5 animate-spin" /> : <Check className="size-3.5" />} Save
                  </Button>
                </>
              )}
            </div>
          </div>

          <TabsContent value="changes" className="p-4">
            <ChangeList version={version} onDecision={handleDecision} />
          </TabsContent>

          <TabsContent value="edit" className="max-h-[calc(100vh-15rem)] overflow-y-auto p-4">
            <ContentEditor draft={draft} setDraft={(d) => { setDraft(d); setDirty(true); }} />
          </TabsContent>

          <TabsContent value="layout" className="max-h-[calc(100vh-15rem)] overflow-y-auto p-4">
            <LayoutEditor layout={layout} onApply={applyLayout} />
          </TabsContent>

          <TabsContent value="tools" className="max-h-[calc(100vh-15rem)] overflow-y-auto p-4">
            <ToolsPanel version={version} />
          </TabsContent>
        </Tabs>
      </section>

      {/* Preview */}
      <aside className="space-y-3">
        <div className="panel p-3">
          <div className="mb-2 flex items-center justify-between">
            <p className="eyebrow">Live preview</p>
            <div className="flex gap-1">
              {["pdf", "docx", "tex"].map((f) => (
                <Button key={f} size="sm" variant="ghost" className="h-7 px-2 text-[11px]"
                  onClick={() => downloadExport(version.id, f, `resume.${f}`).catch((e) => toast.error(e.message))}>
                  <Download className="size-3" /> {f.toUpperCase()}
                </Button>
              ))}
            </div>
          </div>
          <div className="max-h-[calc(100vh-13rem)] overflow-y-auto rounded-lg bg-[#0a0d13] p-2">
            <div className="origin-top scale-[0.92]">
              <ResumePreview content={previewContent} layout={layout} />
            </div>
          </div>
        </div>
        <div className="panel px-4 py-3 text-[11.5px] text-[var(--color-muted)]">
          <p className="flex items-center gap-1.5"><FileCode2 className="size-3.5" /> Exports are generated from the saved version.</p>
          <p className="mt-1 text-[var(--color-dim)]">{version.label} · updated {new Date(version.updated_at * 1000).toLocaleString()}</p>
        </div>
      </aside>
    </div>
  );
}

/* ------------------------------------------------------------------ */

function ChangeCard({
  change, onDecision, onExplain, explanation, explaining,
}: {
  change: ResumeChange;
  onDecision: (c: ResumeChange, a: "accept" | "reject") => void;
  onExplain: (c: ResumeChange) => void;
  explanation?: string;
  explaining: boolean;
}) {
  const [open, setOpen] = useState(false);
  const tone = change.status === "rejected" ? "danger" : change.status === "accepted" ? "success" : "neutral";
  return (
    <div className={cn("rounded-xl border p-3",
      change.status === "rejected" ? "border-[var(--color-danger)]/25 bg-[var(--color-danger)]/[0.04]" :
      change.status === "accepted" ? "border-[var(--color-accent-2)]/25 bg-[var(--color-accent-2)]/[0.03]" :
      "border-[var(--color-line)] bg-[var(--color-panel)]/60")}>
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate text-[12.5px] font-medium">{change.field || change.section}</p>
          <p className="mt-0.5 text-[10.5px] uppercase tracking-wider text-[var(--color-dim)]">
            {change.section} · {change.kind}
          </p>
        </div>
        <Badge tone={tone}>{change.status}</Badge>
      </div>
      {change.before && (
        <p className="mt-2 line-clamp-2 rounded-md bg-[var(--color-danger)]/[0.06] px-2 py-1 text-[11.5px] text-[#c9a0a2] line-through decoration-[#f2646a]/50">
          {change.before}
        </p>
      )}
      <p className="mt-1 line-clamp-3 rounded-md bg-[var(--color-accent-2)]/[0.06] px-2 py-1 text-[11.5px] text-[#a9e6d4]">
        {change.after}
      </p>
      <button onClick={() => setOpen(!open)} className="mt-1.5 flex items-center gap-1 text-[11px] text-[var(--color-muted)] hover:text-white">
        Why this changed <ChevronDown className={cn("size-3 transition-transform", open && "rotate-180")} />
      </button>
      {open && (
        <div className="mt-1.5 rounded-md border border-[var(--color-line)] bg-[var(--color-bg)]/60 p-2">
          <p className="text-[11.5px] leading-relaxed text-[var(--color-muted)]">{change.rationale || "No rationale recorded."}</p>
          {change.evidence && <p className="mt-1 text-[11px] text-[var(--color-dim)]">Evidence: {change.evidence}</p>}
        </div>
      )}
      {explanation && (
        <p className="mt-2 whitespace-pre-wrap rounded-md border border-[var(--color-accent)]/20 bg-[var(--color-accent)]/[0.05] p-2 text-[11.5px] leading-relaxed text-[#b9cdfd]">
          {explanation}
        </p>
      )}
      <div className="mt-2 flex items-center gap-1.5">
        {change.status !== "rejected" ? (
          <Button size="sm" variant="ghost" className="h-7 px-2 text-[11px]" onClick={() => onDecision(change, "reject")}>
            <X className="size-3" /> Reject
          </Button>
        ) : (
          <Button size="sm" variant="ghost" className="h-7 px-2 text-[11px]" onClick={() => onDecision(change, "accept")}>
            <Undo2 className="size-3" /> Re-apply
          </Button>
        )}
        {change.status === "pending" && (
          <Button size="sm" variant="ghost" className="h-7 px-2 text-[11px]" onClick={() => onDecision(change, "accept")}>
            <Check className="size-3" /> Keep
          </Button>
        )}
        <button onClick={() => onExplain(change)} disabled={explaining}
          className="ml-auto flex items-center gap-1 text-[11px] text-[var(--color-accent)] hover:underline disabled:opacity-50">
          {explaining ? <Loader2 className="size-3 animate-spin" /> : <Sparkles className="size-3" />} Explain
        </button>
      </div>
    </div>
  );
}

function ChangeList({ version, onDecision }: { version: Version; onDecision: (c: ResumeChange, a: "accept" | "reject") => void }) {
  const grouped = useMemo(() => {
    const map = new Map<string, ResumeChange[]>();
    for (const c of version.changes || []) {
      const key = c.section || "other";
      if (!map.has(key)) map.set(key, []);
      map.get(key)!.push(c);
    }
    return [...map.entries()];
  }, [version.changes]);

  if (grouped.length === 0) {
    return <p className="text-[12.5px] text-[var(--color-dim)]">The engine made no tracked edits.</p>;
  }

  return (
    <div className="space-y-5">
      {grouped.map(([section, items]) => (
        <div key={section}>
          <h3 className="mb-2 text-[11px] uppercase tracking-wider text-[var(--color-dim)]">{section}</h3>
          <div className="space-y-2">
            {items.map((c) => (
              <div key={c.id} className="rounded-xl border border-[var(--color-line)] bg-[var(--color-panel)]/40 p-3">
                <div className="flex items-start justify-between gap-2">
                  <p className="text-[12px] font-medium">{c.field}</p>
                  <div className="flex gap-1">
                    <Badge tone={c.severity === "critical" ? "danger" : c.severity === "high" ? "warn" : "neutral"}>{c.severity}</Badge>
                    <Badge tone={c.status === "rejected" ? "danger" : c.status === "accepted" ? "success" : "outline"}>{c.status}</Badge>
                  </div>
                </div>
                <div className="mt-2 grid gap-2 md:grid-cols-2">
                  <div className="rounded-lg bg-[var(--color-danger)]/[0.05] p-2">
                    <p className="mb-1 text-[10px] uppercase tracking-wider text-[var(--color-dim)]">Original</p>
                    <p className="whitespace-pre-wrap text-[12px] leading-relaxed text-[#c9a0a2]">{c.before || "—"}</p>
                  </div>
                  <div className="rounded-lg bg-[var(--color-accent-2)]/[0.05] p-2">
                    <p className="mb-1 text-[10px] uppercase tracking-wider text-[var(--color-dim)]">Optimised</p>
                    <p className="whitespace-pre-wrap text-[12px] leading-relaxed text-[#a9e6d4]">{c.after || "—"}</p>
                  </div>
                </div>
                <p className="mt-2 text-[11.5px] leading-relaxed text-[var(--color-muted)]">{c.rationale}</p>
                <div className="mt-2 flex gap-1.5">
                  {c.status !== "rejected" && (
                    <Button size="sm" variant="ghost" className="h-7 px-2 text-[11px]" onClick={() => onDecision(c, "reject")}>
                      <X className="size-3" /> Reject
                    </Button>
                  )}
                  {c.status === "rejected" && (
                    <Button size="sm" variant="ghost" className="h-7 px-2 text-[11px]" onClick={() => onDecision(c, "accept")}>
                      <Undo2 className="size-3" /> Re-apply
                    </Button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

/* --------------------------- content editing ------------------------ */

function Field({ label, value, onChange, mono }: { label: string; value: string; onChange: (v: string) => void; mono?: boolean }) {
  return (
    <label className="block">
      <span className="mb-1 block text-[10.5px] uppercase tracking-wider text-[var(--color-dim)]">{label}</span>
      <Input value={value} onChange={(e) => onChange(e.target.value)} className={mono ? "font-mono text-[12px]" : ""} />
    </label>
  );
}

function ContentEditor({ draft, setDraft }: { draft: ResumeContent; setDraft: (d: ResumeContent) => void }) {
  const update = (patch: Partial<ResumeContent>) => setDraft({ ...draft, ...patch });

  return (
    <div className="space-y-6">
      <div>
        <h3 className="mb-2 text-[11px] uppercase tracking-wider text-[var(--color-dim)]">Personal</h3>
        <div className="grid gap-2 sm:grid-cols-2">
          <Field label="Name" value={draft.personal.name} onChange={(v) => update({ personal: { ...draft.personal, name: v } })} />
          <Field label="Headline" value={draft.headline} onChange={(v) => update({ headline: v })} />
          <Field label="Email" value={draft.personal.email} onChange={(v) => update({ personal: { ...draft.personal, email: v } })} />
          <Field label="Phone" value={draft.personal.phone} onChange={(v) => update({ personal: { ...draft.personal, phone: v } })} />
          <Field label="Location" value={draft.personal.location} onChange={(v) => update({ personal: { ...draft.personal, location: v } })} />
          <Field label="Links (comma separated)" value={draft.personal.links.map((l) => l.url).join(", ")}
            onChange={(v) => update({ personal: { ...draft.personal, links: v.split(",").map((s) => s.trim()).filter(Boolean).map((url) => ({ label: "link", url })) } })} />
        </div>
      </div>

      <div>
        <h3 className="mb-2 text-[11px] uppercase tracking-wider text-[var(--color-dim)]">Summary</h3>
        <Textarea rows={4} value={draft.summary} onChange={(e) => update({ summary: e.target.value })} />
      </div>

      <div>
        <div className="mb-2 flex items-center justify-between">
          <h3 className="text-[11px] uppercase tracking-wider text-[var(--color-dim)]">Skills</h3>
          <Button size="sm" variant="ghost" className="h-7 text-[11px]"
            onClick={() => update({ skills: [...draft.skills, { group: "New group", items: [] }] })}>
            + Group
          </Button>
        </div>
        <div className="space-y-2">
          {draft.skills.map((g, i) => (
            <div key={i} className="flex gap-2">
              <Input className="w-40" value={g.group}
                onChange={(e) => { const s = [...draft.skills]; s[i] = { ...s[i], group: e.target.value }; update({ skills: s }); }} />
              <Input value={g.items.join(", ")}
                onChange={(e) => { const s = [...draft.skills]; s[i] = { ...s[i], items: e.target.value.split(",").map((x) => x.trim()).filter(Boolean) }; update({ skills: s }); }} />
              <Button size="icon" variant="ghost" onClick={() => update({ skills: draft.skills.filter((_, j) => j !== i) })}>
                <X className="size-3.5" />
              </Button>
            </div>
          ))}
        </div>
      </div>

      <SectionList
        title="Experience"
        items={draft.experience}
        onChange={(items) => update({ experience: items })}
        blank={{ company: "", role: "", location: "", start: "", end: "", bullets: [], technologies: [] }}
        render={(e, i, set) => (
          <>
            <div className="grid gap-2 sm:grid-cols-2">
              <Field label="Role" value={e.role} onChange={(v) => set({ ...e, role: v })} />
              <Field label="Company" value={e.company} onChange={(v) => set({ ...e, company: v })} />
              <Field label="Start" value={e.start} onChange={(v) => set({ ...e, start: v })} />
              <Field label="End" value={e.end} onChange={(v) => set({ ...e, end: v })} />
              <Field label="Location" value={e.location} onChange={(v) => set({ ...e, location: v })} />
              <Field label="Technologies" value={e.technologies.join(", ")} onChange={(v) => set({ ...e, technologies: v.split(",").map((x) => x.trim()).filter(Boolean) })} />
            </div>
            <label className="mt-2 block">
              <span className="mb-1 block text-[10.5px] uppercase tracking-wider text-[var(--color-dim)]">Bullets (one per line)</span>
              <Textarea rows={5} value={e.bullets.join("\n")} onChange={(ev) => set({ ...e, bullets: ev.target.value.split("\n").filter((x) => x.trim()) })} />
            </label>
          </>
        )}
      />

      <SectionList
        title="Projects"
        items={draft.projects}
        onChange={(items) => update({ projects: items })}
        blank={{ name: "", subtitle: "", link: "", bullets: [], technologies: [] }}
        render={(p, i, set) => (
          <>
            <div className="grid gap-2 sm:grid-cols-3">
              <Field label="Name" value={p.name} onChange={(v) => set({ ...p, name: v })} />
              <Field label="Subtitle" value={p.subtitle} onChange={(v) => set({ ...p, subtitle: v })} />
              <Field label="Link" value={p.link} onChange={(v) => set({ ...p, link: v })} />
            </div>
            <label className="mt-2 block">
              <span className="mb-1 block text-[10.5px] uppercase tracking-wider text-[var(--color-dim)]">Bullets (one per line)</span>
              <Textarea rows={4} value={p.bullets.join("\n")} onChange={(ev) => set({ bullets: ev.target.value.split("\n").filter((x) => x.trim()) } as typeof p)} />
            </label>
          </>
        )}
      />

      <SectionList
        title="Education"
        items={draft.education}
        onChange={(items) => update({ education: items })}
        blank={{ institution: "", degree: "", field: "", location: "", start: "", end: "", details: [] }}
        render={(ed, i, set) => (
          <div className="grid gap-2 sm:grid-cols-2">
            <Field label="Institution" value={ed.institution} onChange={(v) => set({ ...ed, institution: v })} />
            <Field label="Degree" value={ed.degree} onChange={(v) => set({ ...ed, degree: v })} />
            <Field label="Field" value={ed.field} onChange={(v) => set({ ...ed, field: v })} />
            <Field label="Details" value={ed.details.join(" · ")} onChange={(v) => set({ ...ed, details: v.split("·").map((x) => x.trim()).filter(Boolean) })} />
            <Field label="Start" value={ed.start} onChange={(v) => set({ ...ed, start: v })} />
            <Field label="End" value={ed.end} onChange={(v) => set({ ...ed, end: v })} />
          </div>
        )}
      />
    </div>
  );
}

function SectionList<T>({
  title, items, onChange, blank, render,
}: {
  title: string;
  items: T[];
  onChange: (items: T[]) => void;
  blank: T;
  render: (item: T, index: number, set: (v: T) => void) => React.ReactNode;
}) {
  return (
    <div>
      <div className="mb-2 flex items-center justify-between">
        <h3 className="text-[11px] uppercase tracking-wider text-[var(--color-dim)]">{title}</h3>
        <Button size="sm" variant="ghost" className="h-7 text-[11px]" onClick={() => onChange([...items, blank])}>+ Add</Button>
      </div>
      <div className="space-y-3">
        {items.map((item, i) => (
          <div key={i} className="rounded-xl border border-[var(--color-line)] bg-[var(--color-panel)]/50 p-3">
            <div className="mb-2 flex justify-end">
              <Button size="icon" variant="ghost" onClick={() => onChange(items.filter((_, j) => j !== i))}>
                <X className="size-3.5" />
              </Button>
            </div>
            {render(item, i, (v) => { const next = [...items]; next[i] = v; onChange(next); })}
          </div>
        ))}
      </div>
    </div>
  );
}

/* ----------------------------- layout ------------------------------- */

function LayoutEditor({ layout, onApply }: { layout: Layout; onApply: (l: Partial<Layout>) => void }) {
  return (
    <div className="space-y-6">
      <div>
        <h3 className="mb-2 text-[11px] uppercase tracking-wider text-[var(--color-dim)]">Template</h3>
        <div className="grid gap-2 sm:grid-cols-2">
          {TEMPLATES.map((t) => (
            <button key={t.id} onClick={() => onApply({ template: t.id })}
              className={cn("rounded-xl border p-3 text-left transition-colors",
                layout.template === t.id
                  ? "border-[var(--color-accent)] bg-[var(--color-accent)]/[0.07]"
                  : "border-[var(--color-line)] bg-[var(--color-panel)]/50 hover:border-[#2b3a52]")}>
              <p className="text-[12.5px] font-medium">{t.name}</p>
              <p className="mt-1 text-[11px] leading-relaxed text-[var(--color-muted)]">{t.note}</p>
            </button>
          ))}
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <p className="mb-1.5 text-[11px] uppercase tracking-wider text-[var(--color-dim)]">Font size · {layout.font_size}pt</p>
          <Slider value={[layout.font_size]} min={8} max={12} step={0.5} onValueChange={([v]) => onApply({ font_size: v })} />
        </div>
        <div>
          <p className="mb-1.5 text-[11px] uppercase tracking-wider text-[var(--color-dim)]">Margin · {layout.margin_mm}mm</p>
          <Slider value={[layout.margin_mm]} min={10} max={24} step={1} onValueChange={([v]) => onApply({ margin_mm: v })} />
        </div>
        <div>
          <p className="mb-1.5 text-[11px] uppercase tracking-wider text-[var(--color-dim)]">Line spacing · {layout.line_spacing.toFixed(2)}</p>
          <Slider value={[layout.line_spacing]} min={1.1} max={1.6} step={0.05} onValueChange={([v]) => onApply({ line_spacing: v })} />
        </div>
        <div>
          <p className="mb-1.5 text-[11px] uppercase tracking-wider text-[var(--color-dim)]">Accent</p>
          <div className="flex items-center gap-2">
            <Input type="color" value={layout.accent} onChange={(e) => onApply({ accent: e.target.value })}
              className="h-9 w-14 cursor-pointer p-1" />
            <Input value={layout.accent} onChange={(e) => onApply({ accent: e.target.value })} className="font-mono text-[12px]" />
          </div>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <div>
          <p className="mb-1.5 text-[11px] uppercase tracking-wider text-[var(--color-dim)]">Font family</p>
          <Select value={layout.font_family} onChange={(v) => onApply({ font_family: v })}
            options={["Inter", "Helvetica", "Arial", "Georgia", "Times", "Calibri", "JetBrains Mono"].map((f) => ({ value: f, label: f }))} />
        </div>
        <div>
          <p className="mb-1.5 text-[11px] uppercase tracking-wider text-[var(--color-dim)]">Page</p>
          <Select value={layout.page_size} onChange={(v) => onApply({ page_size: v as "a4" | "letter" })}
            options={[{ value: "a4", label: "A4" }, { value: "letter", label: "Letter" }]} />
        </div>
        <div>
          <p className="mb-1.5 text-[11px] uppercase tracking-wider text-[var(--color-dim)]">Heading style</p>
          <Select value={layout.heading_style} onChange={(v) => onApply({ heading_style: v as Layout["heading_style"] })}
            options={[{ value: "rule", label: "Rule" }, { value: "caps", label: "Caps" }, { value: "block", label: "Block" }]} />
        </div>
      </div>

      <div className="flex items-center gap-3 rounded-xl border border-[var(--color-line)] bg-[var(--color-panel)]/50 p-3">
        <Switch checked={layout.show_photo} onCheckedChange={(v) => onApply({ show_photo: v })} />
        <div>
          <p className="text-[12.5px]">Photo placeholder</p>
          <p className="text-[11px] text-[var(--color-dim)]">Off by default — many ATS and US employers prefer no photo.</p>
        </div>
      </div>
    </div>
  );
}
