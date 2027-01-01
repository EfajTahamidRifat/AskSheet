// Small client for the AskSheet API.
// In development set NEXT_PUBLIC_API_BASE=http://127.0.0.1:8000. In production
// the API server serves this app, so the same origin is used.

export const API_BASE = (process.env.NEXT_PUBLIC_API_BASE ?? "").replace(/\/$/, "");

export type Author = {
  name: string;
  email: string;
  portfolio: string;
  github: string;
  message: string;
};

export type About = {
  project: { name: string; tagline: string; repository: string; based_on: string };
  author: Author;
  version: string;
};

export type Provider = {
  id: string;
  label: string;
  example_model: string;
  key_env: string;
  server_key: boolean;
};

export type Config = {
  provider: string;
  model: string | null;
  kernel_mode: string;
  max_upload_mb: number;
  allowed_file_types: string[];
  allow_user_keys: boolean;
  providers: Provider[];
  ready: boolean;
  problem: string | null;
};

export type Artifact = { name: string; url: string };

export type Exchange = {
  question: string;
  answer: string;
  status: string;
  code: string[];
  artifacts: Artifact[];
  asked_at: number;
  seconds: number;
  steps?: { from: string; to: string; message: string }[];
};

export type SessionInfo = { session_id: string; files: string[]; history: Exchange[] };

export type ProviderChoice = { provider: string; model: string; api_key: string };

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, init);
  } catch {
    throw new ApiError(0, "Cannot reach the AskSheet server. Is it running?");
  }
  if (!res.ok) {
    let message = `Request failed (${res.status}).`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail) && body.detail[0]?.msg) message = body.detail[0].msg;
    } catch {
      /* keep the default message */
    }
    throw new ApiError(res.status, message);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const api = {
  about: () => request<About>("/api/about"),
  config: () => request<Config>("/api/config"),
  startSession: (choice?: ProviderChoice) =>
    request<SessionInfo>("/api/sessions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(choice ?? {}),
    }),
  upload: (sessionId: string, files: File[]) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    return request<{ uploaded: string[]; files: string[] }>(`/api/sessions/${sessionId}/files`, {
      method: "POST",
      body: form,
    });
  },
  ask: (sessionId: string, question: string) =>
    request<Exchange>(`/api/sessions/${sessionId}/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    }),
  closeSession: (sessionId: string) =>
    request<void>(`/api/sessions/${sessionId}`, { method: "DELETE" }),
  reportUrl: (sessionId: string, format: "html" | "markdown") =>
    `${API_BASE}/api/sessions/${sessionId}/report?format=${format}`,
  fileUrl: (url: string) => `${API_BASE}${url}`,
};
