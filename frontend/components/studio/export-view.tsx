"use client";
import { useEffect, useState } from "react";
import {
  AlertTriangle, Check, Copy, Download, FileCode2, FileDown, FileText, Loader2, Play,
  RefreshCw, Terminal,
} from "lucide-react";
import { toast } from "sonner";
import { api, downloadExport } from "@/lib/api";
import type { Version } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/input";

const FORMATS = [
  { id: "pdf", label: "PDF", icon: FileDown, blurb: "Single-column, selectable text, ATS-safe.", tone: "accent" as const },
  { id: "docx", label: "DOCX", icon: FileText, blurb: "Real Word paragraphs and list styles.", tone: "neutral" as const },
  { id: "tex", label: "LaTeX", icon: FileCode2, blurb: "Clean, compilable source. Preamble preserved.", tone: "neutral" as const },
  { id: "txt", label: "Plain text", icon: FileText, blurb: "For portals that only accept pasted text.", tone: "neutral" as const },
  { id: "json", label: "JSON", icon: CodeIcon, blurb: "Structured content + scores for backups.", tone: "neutral" as const },
];

function CodeIcon(props: React.ComponentProps<typeof FileCode2>) {
  return <FileCode2 {...props} />;
}

export function ExportView({ version }: { version: Version }) {
  const [latex, setLatex] = useState(version.latex || "");
  const [compilerAvailable, setCompilerAvailable] = useState<boolean | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [compileLog, setCompileLog] = useState<string | null>(null);
  const [preserved, setPreserved] = useState(false);

  const fileName = `${(version.content.personal.name || "resume").toLowerCase().replace(/\s+/g, "-")}-${version.id.slice(-6)}`;

  useEffect(() => {
    setLatex(version.latex || "");
  }, [version.id, version.latex]);

  useEffect(() => {
    api.config().then((c) => setCompilerAvailable(c.latex_available)).catch(() => setCompilerAvailable(false));
    api.renderLatex(version.id).then((r) => {
      setLatex(r.latex);
      setPreserved(r.preserved_source);
    }).catch(() => null);
  }, [version.id]);

  const download = async (format: string) => {
    setBusy(format);
    try {
      await downloadExport(version.id, format, `${fileName}.${format}`);
      toast.success(`${format.toUpperCase()} downloaded`);
    } catch (err) {
      toast.error("Download failed", { description: err instanceof Error ? err.message : "" });
    } finally {
      setBusy(null);
    }
  };

  const compile = async () => {
    setBusy("compile");
    setCompileLog(null);
    try {
      const res = await api.compileLatex(latex);
      const type = res.headers.get("content-type") || "";
      if (type.includes("application/json")) {
        const data = await res.json();
        setCompileLog(data.log || "Compilation failed.");
        toast.error("LaTeX did not compile", { description: data.available === false ? "No compiler installed." : "See the compiler log." });
      } else {
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `${fileName}.pdf`;
        a.click();
        URL.revokeObjectURL(url);
        toast.success("Compiled PDF downloaded");
      }
    } catch (err) {
      toast.error("Compile request failed", { description: err instanceof Error ? err.message : "" });
    } finally {
      setBusy(null);
    }
  };

  const render = async () => {
    setBusy("render");
    try {
      const r = await api.renderLatex(version.id);
      setLatex(r.latex);
      setPreserved(r.preserved_source);
      toast.success("LaTeX regenerated from the current resume");
    } catch (err) {
      toast.error("Render failed", { description: err instanceof Error ? err.message : "" });
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {FORMATS.map((f) => (
          <button key={f.id} onClick={() => download(f.id)} disabled={busy !== null}
            className="panel group flex flex-col items-start gap-2 p-4 text-left transition-colors hover:border-[#2b3a52] disabled:opacity-60">
            <div className="flex w-full items-center justify-between">
              <f.icon className="size-4 text-[var(--color-accent)]" />
              {busy === f.id ? <Loader2 className="size-3.5 animate-spin" /> : <Download className="size-3.5 text-[var(--color-dim)] group-hover:text-white" />}
            </div>
            <div>
              <p className="text-[13px] font-medium">{f.label}</p>
              <p className="mt-0.5 text-[11px] leading-relaxed text-[var(--color-muted)]">{f.blurb}</p>
            </div>
          </button>
        ))}
      </div>

      <div className="grid gap-4 xl:grid-cols-[1.4fr_1fr]">
        <section className="panel overflow-hidden">
          <div className="flex flex-wrap items-center gap-2 border-b border-[var(--color-line)] p-3">
            <FileCode2 className="size-4 text-[var(--color-accent)]" />
            <h3 className="text-sm font-semibold">LaTeX source</h3>
            {preserved && <Badge tone="success">preamble preserved</Badge>}
            <div className="ml-auto flex items-center gap-1">
              <Button size="sm" variant="ghost" onClick={render} disabled={busy !== null}>
                {busy === "render" ? <Loader2 className="size-3.5 animate-spin" /> : <RefreshCw className="size-3.5" />} Regenerate
              </Button>
              <Button size="sm" variant="ghost" onClick={() => { navigator.clipboard.writeText(latex); toast.success("LaTeX copied"); }}>
                <Copy className="size-3.5" /> Copy
              </Button>
              <Button size="sm" variant="secondary" onClick={() => {
                const blob = new Blob([latex], { type: "application/x-tex" });
                const url = URL.createObjectURL(blob);
                const a = document.createElement("a"); a.href = url; a.download = `${fileName}.tex`; a.click();
                URL.revokeObjectURL(url);
              }}>
                <Download className="size-3.5" /> .tex
              </Button>
            </div>
          </div>
          <Textarea
            value={latex}
            onChange={(e) => setLatex(e.target.value)}
            rows={22}
            spellCheck={false}
            className="code-scroll rounded-none border-0 bg-[#080c12] font-mono text-[11.5px] leading-relaxed focus:ring-0"
          />
          <div className="flex items-center gap-2 border-t border-[var(--color-line)] p-3">
            <Button size="sm" className="gap-2" onClick={compile} disabled={busy !== null}>
              {busy === "compile" ? <Loader2 className="size-3.5 animate-spin" /> : <Play className="size-3.5" />}
              Compile to PDF
            </Button>
            <span className="text-[11px] text-[var(--color-muted)]">
              {compilerAvailable === null ? "Checking compiler…" :
                compilerAvailable ? "TeX distribution detected on the server." :
                "No LaTeX compiler on the server — the .tex file still downloads and compiles locally."}
            </span>
          </div>
        </section>

        <div className="space-y-4">
          <section className="panel p-5">
            <div className="flex items-center gap-2">
              <Terminal className="size-4 text-[var(--color-muted)]" />
              <h3 className="text-sm font-semibold">Compiler output</h3>
            </div>
            <pre className="mt-2 max-h-64 overflow-auto rounded-lg border border-[var(--color-line)] bg-[#080c12] p-3 text-[11px] leading-relaxed text-[var(--color-muted)]">
{compileLog || "No compilation yet. Output appears here after pressing Compile to PDF."}
            </pre>
          </section>

          <section className="panel p-5">
            <h3 className="text-sm font-semibold">Export checklist</h3>
            <ul className="mt-2 space-y-2 text-[12px] text-[var(--color-muted)]">
              <li className="flex gap-2"><Check className="mt-0.5 size-3.5 shrink-0 text-[var(--color-accent-2)]" /> Text is selectable in PDF (not an image).</li>
              <li className="flex gap-2"><Check className="mt-0.5 size-3.5 shrink-0 text-[var(--color-accent-2)]" /> DOCX uses native paragraphs and bullets.</li>
              <li className="flex gap-2"><Check className="mt-0.5 size-3.5 shrink-0 text-[var(--color-accent-2)]" /> LaTeX compiles with pdflatex — no exotic packages.</li>
              <li className="flex gap-2"><AlertTriangle className="mt-0.5 size-3.5 shrink-0 text-[var(--color-warn)]" /> Check page count after export; recruiters rarely read past page two.</li>
            </ul>
          </section>
        </div>
      </div>
    </div>
  );
}
