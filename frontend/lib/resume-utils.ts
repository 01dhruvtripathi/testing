import type { CSSProperties } from "react";
import type { Layout, ResumeContent } from "./types";

export const SECTION_LABELS: Record<string, string> = {
  summary: "Summary",
  skills: "Skills",
  experience: "Experience",
  projects: "Projects",
  education: "Education",
  certifications: "Certifications",
  publications: "Publications",
  awards: "Awards",
  activities: "Activities",
};

export const DEFAULT_LAYOUT: Layout = {
  template: "modern",
  font_family: "Inter",
  font_size: 10,
  margin_mm: 16,
  line_spacing: 1.25,
  accent: "#1f6feb",
  page_size: "a4",
  page_target: 1,
  heading_style: "rule",
  bullets_style: "dot",
  show_photo: false,
};

export const TEMPLATES = [
  { id: "modern", name: "Modern ATS", note: "Single column, rule headings, accent colour." },
  { id: "classic", name: "Classic Professional", note: "Conservative spacing, serif-friendly." },
  { id: "compact", name: "Compact One-Page", note: "Tighter type for dense experience." },
  { id: "technical", name: "Technical / SWE", note: "Skills and projects forward." },
  { id: "research", name: "Research / Academic", note: "Education and publications first." },
];

export const FONT_STACKS: Record<string, string> = {
  Inter: "var(--font-geist-sans), Inter, system-ui, sans-serif",
  Helvetica: "Helvetica, Arial, sans-serif",
  Arial: "Arial, Helvetica, sans-serif",
  Georgia: "Georgia, 'Times New Roman', serif",
  Times: "'Times New Roman', Times, serif",
  Calibri: "Calibri, 'Segoe UI', sans-serif",
  "JetBrains Mono": "var(--font-geist-mono), ui-monospace, monospace",
};

export function dateRange(start: string, end: string) {
  if (start && end) return `${start} — ${end}`;
  return start || end || "";
}

export function flatten(text: string) {
  return (text || "").replace(/\s*\n\s*/g, " ").trim();
}

export function orderedSections(c: ResumeContent): string[] {
  const present = new Set<string>();
  if (c.summary) present.add("summary");
  if (c.skills?.length) present.add("skills");
  if (c.experience?.length) present.add("experience");
  if (c.projects?.length) present.add("projects");
  if (c.education?.length) present.add("education");
  if (c.certifications?.length) present.add("certifications");
  if (c.publications?.length) present.add("publications");
  if (c.awards?.length) present.add("awards");
  if (c.activities?.length) present.add("activities");
  const order = (c.section_order || []).filter((s) => present.has(s));
  for (const key of present) if (!order.includes(key)) order.push(key);
  return order;
}

export function wordCount(c: ResumeContent): number {
  const parts: string[] = [c.summary, c.headline];
  c.experience?.forEach((e) => parts.push(...e.bullets));
  c.projects?.forEach((p) => parts.push(...p.bullets));
  c.skills?.forEach((g) => parts.push(...g.items));
  return parts.join(" ").split(/\s+/).filter(Boolean).length;
}

export function layoutCss(layout: Partial<Layout>): CSSProperties {
  return {
    ["--paper-font" as string]: FONT_STACKS[layout.font_family || "Inter"] || FONT_STACKS.Inter,
    ["--paper-size" as string]: `${layout.font_size ?? 10}pt`,
    ["--paper-leading" as string]: String(layout.line_spacing ?? 1.25),
    ["--paper-pad" as string]: `${layout.margin_mm ?? 16}mm`,
    ["--paper-accent" as string]: layout.accent || "#1f6feb",
  };
}
