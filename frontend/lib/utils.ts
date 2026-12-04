import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function pct(n: number) {
  return `${Math.round(n * 100)}%`;
}

export function timeAgo(ts: number) {
  const s = Math.floor(Date.now() / 1000 - ts);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}

export function scoreTone(score: number) {
  if (score >= 75) return { text: "text-[var(--color-accent-2)]", bg: "bg-[var(--color-accent-2)]" };
  if (score >= 55) return { text: "text-[var(--color-warn)]", bg: "bg-[var(--color-warn)]" };
  return { text: "text-[var(--color-danger)]", bg: "bg-[var(--color-danger)]" };
}

export function slug(s: string) {
  return s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
}
