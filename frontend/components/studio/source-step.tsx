"use client";
import { useRef, useState } from "react";
import {
  AlertTriangle, Check, FileCode2, FileText, Loader2, Paperclip, Sparkles, Trash2, Upload, X,
} from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import type { DocumentRecord, Kind } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

type ResumeMode = "upload" | "paste" | "latex";

export function SourceStep({
  onAnalyse, busy, initialResume, initialJd,
}: {
  onAnalyse: (resume: DocumentRecord, jd: DocumentRecord, supporting: DocumentRecord[]) => void;
  busy: boolean;
  initialResume?: DocumentRecord | null;
  initialJd?: DocumentRecord | null;
}) {
  const [resume, setResume] = useState<DocumentRecord | null>(initialResume ?? null);
  const [jd, setJd] = useState<DocumentRecord | null>(initialJd ?? null);
  const [supporting, setSupporting] = useState<DocumentRecord[]>([]);
  const [mode, setMode] = useState<ResumeMode>("upload");

  return (
    <div className="grid gap-4 lg:grid-cols-[1.15fr_1fr_0.8fr]">
      <section className="panel p-5">
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span className="grid size-7 place-items-center rounded-lg bg-[var(--color-accent)]/12 text-[var(--color-accent)]">
              <FileText className="size-3.5" />
            </span>
            <h2 className="text-sm font-semibold">Your resume</h2>
          </div>
          {resume && <Badge tone="success"><Check className="size-3" /> ready</Badge>}
        </div>

        <Tabs value={mode} onValueChange={(v) => setMode(v as ResumeMode)}>
          <TabsList className="w-full justify-start">
            <TabsTrigger value="upload">Upload</TabsTrigger>
            <TabsTrigger value="paste">Paste text</TabsTrigger>
            <TabsTrigger value="latex">LaTeX</TabsTrigger>
          </TabsList>
          <TabsContent value="upload" className="mt-4">
            <FileDrop kind="resume" onDone={setResume} hint="PDF, DOCX, DOC, TEX, TXT · up to 15 MB" />
          </TabsContent>
          <TabsContent value="paste" className="mt-4">
            <PasteBox kind="resume" placeholder="Paste your resume text…" onDone={setResume} />
          </TabsContent>
          <TabsContent value="latex" className="mt-4">
            <LatexBox onDone={setResume} />
          </TabsContent>
        </Tabs>

        {resume && <DocCard doc={resume} onRemove={() => setResume(null)} />}
      </section>

      <section className="panel p-5">
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span className="grid size-7 place-items-center rounded-lg bg-[var(--color-accent-2)]/12 text-[var(--color-accent-2)]">
              <Sparkles className="size-3.5" />
            </span>
            <h2 className="text-sm font-semibold">Job description</h2>
          </div>
          {jd && <Badge tone="success"><Check className="size-3" /> ready</Badge>}
        </div>
        <Tabs defaultValue="upload">
          <TabsList className="w-full justify-start">
            <TabsTrigger value="upload">Upload</TabsTrigger>
            <TabsTrigger value="paste">Paste text</TabsTrigger>
          </TabsList>
          <TabsContent value="upload" className="mt-4">
            <FileDrop kind="jd" onDone={setJd} hint="PDF, DOCX, DOC, TXT" />
          </TabsContent>
          <TabsContent value="paste" className="mt-4">
            <PasteBox kind="jd" placeholder="Paste the job description…" onDone={setJd} />
          </TabsContent>
        </Tabs>
        {jd && <DocCard doc={jd} onRemove={() => setJd(null)} />}
      </section>

      <section className="panel p-5">
        <div className="mb-4 flex items-center gap-2">
          <span className="grid size-7 place-items-center rounded-lg bg-white/[0.05] text-[var(--color-muted)]">
            <Paperclip className="size-3.5" />
          </span>
          <h2 className="text-sm font-semibold">Supporting docs</h2>
          <span className="ml-auto text-[11px] text-[var(--color-dim)]">optional</span>
        </div>
        <p className="mb-3 text-[12px] leading-relaxed text-[var(--color-muted)]">
          Project write-ups, certifications, portfolio pages or experience notes. Used only to keep
          the resume accurate.
        </p>
        <SupportDrop onDone={(d) => setSupporting((prev) => [...prev, d])} />
        <ul className="mt-3 space-y-2">
          {supporting.map((d) => (
            <li key={d.id} className="flex items-center gap-2 rounded-lg border border-[var(--color-line)] bg-[var(--color-panel)] px-2.5 py-2 text-[12px]">
              <FileCode2 className="size-3.5 shrink-0 text-[var(--color-dim)]" />
              <span className="truncate">{d.filename || "pasted note"}</span>
              <span className="ml-auto shrink-0 text-[10px] text-[var(--color-dim)]">{d.chars}c</span>
              <button
                className="text-[var(--color-dim)] hover:text-[var(--color-danger)]"
                onClick={async () => {
                  setSupporting((p) => p.filter((x) => x.id !== d.id));
                  api.deleteDocument(d.id).catch(() => null);
                }}
              >
                <X className="size-3.5" />
              </button>
            </li>
          ))}
        </ul>
      </section>

      <div className="lg:col-span-3 flex flex-col items-center gap-3 rounded-2xl border border-[var(--color-line)] bg-[rgba(10,15,24,.6)] px-5 py-4 sm:flex-row">
        <div className="text-[12.5px] text-[var(--color-muted)]">
          {resume && jd
            ? "Both documents parsed. The analyser will run nine DeepSeek reasoning stages."
            : "Add a resume and a job description to continue."}
        </div>
        <Button
          className="ml-auto w-full gap-2 sm:w-auto"
          disabled={!resume || !jd || busy}
          onClick={() => resume && jd && onAnalyse(resume, jd, supporting)}
        >
          {busy ? <Loader2 className="size-4 animate-spin" /> : <Sparkles className="size-4" />}
          {busy ? "Working…" : "Analyse fit"}
        </Button>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */

function FileDrop({ kind, onDone, hint }: { kind: Kind; onDone: (d: DocumentRecord) => void; hint: string }) {
  const ref = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);

  const handle = async (file?: File | null) => {
    if (!file) return;
    setBusy(true);
    try {
      const doc = await api.upload(file, kind);
      onDone(doc);
      toast.success(`${file.name} parsed`, { description: `${doc.chars.toLocaleString()} characters extracted` });
      const warnings = doc.meta?.warnings || [];
      warnings.forEach((w) => toast.warning(w));
    } catch (err) {
      toast.error("Upload failed", { description: err instanceof Error ? err.message : "Unknown error" });
    } finally {
      setBusy(false);
      if (ref.current) ref.current.value = "";
    }
  };

  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); handle(e.dataTransfer.files?.[0]); }}
      className={cn(
        "flex flex-col items-center justify-center gap-2 rounded-xl border border-dashed px-4 py-8 text-center transition-colors",
        over ? "border-[var(--color-accent)] bg-[var(--color-accent)]/5" : "border-[var(--color-line)] bg-[var(--color-panel)]/50"
      )}
    >
      <input
        ref={ref} type="file" className="hidden"
        accept=".pdf,.docx,.doc,.tex,.txt,.md"
        onChange={(e) => handle(e.target.files?.[0])}
      />
      {busy ? <Loader2 className="size-5 animate-spin text-[var(--color-accent)]" /> : <Upload className="size-5 text-[var(--color-dim)]" />}
      <button className="text-[13px] font-medium hover:text-[var(--color-accent)]" onClick={() => ref.current?.click()} disabled={busy}>
        {busy ? "Parsing…" : "Choose a file or drop it here"}
      </button>
      <span className="text-[11px] text-[var(--color-dim)]">{hint}</span>
    </div>
  );
}

function SupportDrop({ onDone }: { onDone: (d: DocumentRecord) => void }) {
  const ref = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  return (
    <>
      <input
        ref={ref} type="file" className="hidden" accept=".pdf,.docx,.doc,.tex,.txt,.md"
        onChange={async (e) => {
          const file = e.target.files?.[0];
          if (!file) return;
          setBusy(true);
          try {
            const doc = await api.upload(file, "supporting");
            onDone(doc);
            toast.success("Supporting document added");
          } catch (err) {
            toast.error("Upload failed", { description: err instanceof Error ? err.message : "" });
          } finally {
            setBusy(false);
            if (ref.current) ref.current.value = "";
          }
        }}
      />
      <Button variant="secondary" size="sm" className="w-full gap-2" disabled={busy} onClick={() => ref.current?.click()}>
        {busy ? <Loader2 className="size-3.5 animate-spin" /> : <Paperclip className="size-3.5" />} Add document
      </Button>
    </>
  );
}

function PasteBox({ kind, placeholder, onDone }: { kind: Kind; placeholder: string; onDone: (d: DocumentRecord) => void }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <div className="space-y-2">
      <Textarea rows={8} value={text} placeholder={placeholder} onChange={(e) => setText(e.target.value)} className="font-mono text-[12px]" />
      <div className="flex items-center justify-between">
        <span className="text-[11px] text-[var(--color-dim)]">{text.length.toLocaleString()} chars</span>
        <Button
          size="sm" disabled={text.trim().length < 40 || busy}
          onClick={async () => {
            setBusy(true);
            try {
              const doc = await api.textDocument(kind, text);
              onDone(doc);
              toast.success("Text parsed", { description: `${doc.chars.toLocaleString()} characters` });
            } catch (err) {
              toast.error("Could not parse text", { description: err instanceof Error ? err.message : "" });
            } finally { setBusy(false); }
          }}
        >
          {busy ? <Loader2 className="size-3.5 animate-spin" /> : "Use text"}
        </Button>
      </div>
    </div>
  );
}

function LatexBox({ onDone }: { onDone: (d: DocumentRecord) => void }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <span className="text-[11px] text-[var(--color-muted)]">Paste your complete .tex source — preamble is preserved for export.</span>
        <Badge tone="outline">LaTeX</Badge>
      </div>
      <Textarea
        rows={12} value={text} onChange={(e) => setText(e.target.value)}
        placeholder={"\\documentclass{article}\n\\begin{document}\n..."}
        className="code-scroll font-mono text-[11.5px] leading-relaxed"
        spellCheck={false}
      />
      <div className="flex items-center justify-between">
        <span className="text-[11px] text-[var(--color-dim)]">{text.length.toLocaleString()} chars</span>
        <Button
          size="sm" disabled={text.trim().length < 80 || busy}
          onClick={async () => {
            setBusy(true);
            try {
              const doc = await api.textDocument("resume", text, "pasted.tex", "latex");
              onDone(doc);
              toast.success("LaTeX parsed", { description: `${doc.chars.toLocaleString()} characters of text` });
            } catch (err) {
              toast.error("Could not parse LaTeX", { description: err instanceof Error ? err.message : "" });
            } finally { setBusy(false); }
          }}
        >
          {busy ? <Loader2 className="size-3.5 animate-spin" /> : "Use LaTeX"}
        </Button>
      </div>
    </div>
  );
}

function DocCard({ doc, onRemove }: { doc: DocumentRecord; onRemove: () => void }) {
  return (
    <div className="mt-3 rounded-xl border border-[var(--color-line)] bg-[var(--color-panel)] p-3">
      <div className="flex items-center gap-2">
        <Check className="size-3.5 text-[var(--color-accent-2)]" />
        <span className="truncate text-[12.5px]">{doc.filename || "Pasted text"}</span>
        <span className="ml-auto text-[10.5px] text-[var(--color-dim)]">{doc.chars.toLocaleString()} chars</span>
        <button onClick={onRemove} className="text-[var(--color-dim)] hover:text-[var(--color-danger)]">
          <Trash2 className="size-3.5" />
        </button>
      </div>
      <p className="mt-2 line-clamp-3 text-[11.5px] leading-relaxed text-[var(--color-muted)]">
        {doc.text.slice(0, 220)}
      </p>
      {(doc.meta?.warnings?.length ?? 0) > 0 && (
        <p className="mt-2 flex items-start gap-1.5 text-[11px] text-[var(--color-warn)]">
          <AlertTriangle className="mt-0.5 size-3 shrink-0" /> {doc.meta.warnings![0]}
        </p>
      )}
    </div>
  );
}
