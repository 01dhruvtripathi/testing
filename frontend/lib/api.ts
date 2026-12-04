import type {
  AtsStatus, DiffSection, DocumentRecord, Job, Kind, Project, ResumeContent,
  ToolName, Version, VersionSummary,
} from "./types";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE?.replace(/\/$/, "") || "http://127.0.0.1:8000/api";

export class ApiError extends Error {
  status: number;
  detail: unknown;
  constructor(message: string, status: number, detail?: unknown) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
      cache: "no-store",
    });
  } catch {
    throw new ApiError(
      `Cannot reach the backend at ${API_BASE}. Is the FastAPI server running?`,
      0
    );
  }
  if (!res.ok) {
    let detail: unknown = null;
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      detail = body?.detail ?? body;
      message = typeof body?.detail === "string" ? body.detail : body?.error || message;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(message, res.status, detail);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

/* ------------------------------- system -------------------------------- */
export const api = {
  health: () => request<{ ok: boolean; model: string; ai_configured: boolean }>("/health"),
  aiStatus: () => request<AtsStatus>("/ai/status"),
  config: () =>
    request<{
      model: string; max_upload_mb: number; max_supporting_docs: number; allowed_types: string[];
      templates: { id: string; name: string; description: string }[]; latex_available: boolean;
    }>("/config"),

  /* ----------------------------- documents ----------------------------- */
  upload: async (file: File, kind: Kind): Promise<DocumentRecord> => {
    const form = new FormData();
    form.append("file", file);
    form.append("kind", kind);
    const res = await fetch(`${API_BASE}/documents/upload`, { method: "POST", body: form });
    if (!res.ok) {
      let message = `Upload failed (${res.status})`;
      try {
        const body = await res.json();
        if (typeof body?.detail === "string") message = body.detail;
      } catch { /* ignore */ }
      throw new ApiError(message, res.status);
    }
    return res.json();
  },
  textDocument: (kind: Kind, text: string, filename?: string, format: "text" | "latex" = "text") =>
    request<DocumentRecord>("/documents/text", {
      method: "POST",
      body: JSON.stringify({ kind, text, filename, format }),
    }),
  getDocument: (id: string) => request<DocumentRecord>(`/documents/${id}`),
  deleteDocument: (id: string) => request<{ deleted: boolean }>(`/documents/${id}`, { method: "DELETE" }),

  /* ------------------------------ projects ----------------------------- */
  createProject: (body: {
    name: string; resume_document_id?: string | null; jd_document_id?: string | null;
    supporting_document_ids?: string[];
  }) => request<Project>("/projects", { method: "POST", body: JSON.stringify(body) }),
  listProjects: () => request<{ items: Project[] }>("/projects"),
  getProject: (id: string) => request<Project>(`/projects/${id}`),
  updateProject: (id: string, body: Record<string, unknown>) =>
    request<Project>(`/projects/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteProject: (id: string) => request<{ deleted: boolean }>(`/projects/${id}`, { method: "DELETE" }),

  /* ---------------------------- jobs / ai ------------------------------ */
  analyse: (body: {
    resume_document_id?: string | null; resume_text?: string; jd_document_id?: string | null;
    jd_text?: string; supporting_document_ids?: string[]; target_role?: string; project_id?: string;
  }) => request<{ job_id: string; status: string }>("/analysis/run", { method: "POST", body: JSON.stringify(body) }),
  optimise: (projectId: string, body: {
    label?: string; role_family?: string; layout?: Record<string, unknown>;
    analysis?: unknown; source?: unknown;
  }) =>
    request<{ job_id: string; status: string }>(`/projects/${projectId}/optimise`, {
      method: "POST", body: JSON.stringify(body),
    }),
  getJob: (id: string) => request<Job>(`/jobs/${id}`),
  jobEventsUrl: (id: string) => `${API_BASE}/jobs/${id}/events`,

  runTool: (body: {
    tool: ToolName; version_id?: string; project_id?: string; jd_text?: string;
    resume_text?: string; extra?: string;
  }) => request<{ tool: string; result: Record<string, unknown> }>("/ai/tools", {
    method: "POST", body: JSON.stringify(body),
  }),

  /* ------------------------------ versions ----------------------------- */
  getVersion: (id: string) => request<Version>(`/versions/${id}`),
  patchVersion: (id: string, body: { content?: ResumeContent; layout?: Record<string, unknown>; label?: string; latex?: string }) =>
    request<Version>(`/versions/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  duplicateVersion: (id: string, label?: string) =>
    request<Version>(`/versions/${id}/duplicate`, { method: "POST", body: JSON.stringify({ label }) }),
  deleteVersion: (id: string) => request<{ deleted: boolean }>(`/versions/${id}`, { method: "DELETE" }),
  restoreVersion: (id: string, index: number) =>
    request<Version>(`/versions/${id}/restore/${index}`, { method: "POST" }),
  diff: (id: string) => request<{ sections: DiffSection[] }>(`/versions/${id}/diff`),
  changeAction: (versionId: string, changeId: string, action: "accept" | "reject") =>
    request<Version>(`/versions/${versionId}/changes/${changeId}`, {
      method: "POST", body: JSON.stringify({ action }),
    }),
  regenerate: (versionId: string, section: string, instruction: string) =>
    request<Version>(`/versions/${versionId}/regenerate`, {
      method: "POST", body: JSON.stringify({ section, instruction }),
    }),
  updateLayout: (versionId: string, layout: Record<string, unknown>) =>
    request<Version>(`/versions/${versionId}/layout`, { method: "PATCH", body: JSON.stringify(layout) }),
  renderLatex: (versionId: string, preserveSource = true) =>
    request<{ latex: string; preserved_source: boolean }>(`/versions/${versionId}/latex`, {
      method: "POST", body: JSON.stringify({ preserve_source: preserveSource }),
    }),
  compileLatex: async (latex: string): Promise<Response> =>
    fetch(`${API_BASE}/latex/compile`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ latex }),
    }),
  exportUrl: (versionId: string, format: string) =>
    `${API_BASE}/versions/${versionId}/export?format=${format}`,
};

export async function downloadExport(versionId: string, format: string, filename: string) {
  const res = await fetch(api.exportUrl(versionId, format));
  if (!res.ok) throw new ApiError(`Export failed (${res.status})`, res.status);
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

/** Streams a plain-text AI response into a callback. */
export async function streamText(
  path: string,
  body: Record<string, unknown>,
  onChunk: (text: string) => void,
  signal?: AbortSignal
): Promise<void> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok || !res.body) {
    throw new ApiError(`AI stream failed (${res.status})`, res.status);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    onChunk(decoder.decode(value, { stream: true }));
  }
}

export type { VersionSummary };
