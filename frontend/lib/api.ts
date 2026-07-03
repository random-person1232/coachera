/** Typed client for the Coachera FastAPI backend (same-origin via Next proxy). */

// Empty by default so every call is a same-origin relative path (e.g.
// "/api/..."), which next.config.ts proxies to the FastAPI backend. This keeps
// the browser same-origin (no CORS) and needs no env var in dev or production.
// Set NEXT_PUBLIC_API_BASE only to intentionally call the backend directly.
export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";

// ---------------------------------------------------------------------------
// Auth: an opaque bearer token kept in localStorage and replayed on every
// request. The backend owns sessions; the SPA just carries the token.
// ---------------------------------------------------------------------------

const TOKEN_KEY = "coachera_token";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  if (typeof window !== "undefined") window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  if (typeof window !== "undefined") window.localStorage.removeItem(TOKEN_KEY);
}

function authHeaders(): Record<string, string> {
  const token = getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

// The AuthProvider registers a handler so an expired/invalid token anywhere in
// the app bounces the user to /login instead of throwing a raw error.
let onUnauthorized: (() => void) | null = null;
export function setUnauthorizedHandler(fn: (() => void) | null): void {
  onUnauthorized = fn;
}

export interface User {
  id: number;
  email: string;
}

export type TaskKind = "study" | "practice" | "project" | "resource";

export type PlanStatus =
  | "onboarding"
  | "outlining"
  | "outline"
  | "generating"
  | "active"
  | "completed"
  | "failed";

export interface Task {
  id: number;
  title: string;
  description: string | null;
  kind: TaskKind;
  /** 0 = Monday … 6 = Sunday. */
  day_index: number;
  resource_url: string | null;
  estimated_minutes: number | null;
  completed: boolean;
  completed_at: string | null;
}

export interface Week {
  id: number;
  week_number: number;
  theme: string;
  summary: string | null;
  /** Weekday indices (0=Mon … 6=Sun) that are intentional rest days. */
  rest_days: number[];
  tasks: Task[];
}

export interface Question {
  id: number;
  order_index: number;
  text: string;
  options: string[];
  answer_option: string | null;
  answer_text: string | null;
}

export interface Progress {
  total_tasks: number;
  completed_tasks: number;
  streak_days: number;
}

/** A glossary keyword the learner can see — term, plain definition, and any
 *  weaker synonyms to avoid. (The deeper AI-only context is never sent here.) */
export interface GlossaryTerm {
  term: string;
  definition: string;
  aliases: string | null;
}

export interface ChatAttachment {
  url: string;
  name: string;
  kind: "image" | "audio" | "video" | "file";
}

export interface Plan {
  id: number;
  goal: string;
  template: string;
  status: PlanStatus;
  title: string | null;
  summary: string | null;
  total_weeks: number | null;
  error: string | null;
  created_at: string;
  updated_at: string;
  glossary: GlossaryTerm[];
  questions: Question[];
  weeks: Week[];
  progress: Progress;
}

export interface PlanListItem {
  id: number;
  goal: string;
  title: string | null;
  status: PlanStatus;
  total_weeks: number | null;
  created_at: string;
  updated_at: string;
  progress: Progress;
}

export interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
  changes: string[];
  attachment: ChatAttachment | null;
  created_at: string;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...authHeaders(),
      ...init?.headers,
    },
  });
  if (!res.ok) {
    if (res.status === 401) {
      clearToken();
      onUnauthorized?.();
    }
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = formatDetail(body.detail) ?? detail;
    } catch {
      /* keep statusText */
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

/** FastAPI returns `detail` as a string for HTTPException, or an array of
 *  validation-error objects for 422. Render either as a readable message
 *  (instead of letting an array stringify to "[object Object]"). */
function formatDetail(detail: unknown): string | null {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const msgs = detail
      .map((e) => (e && typeof e === "object" ? (e as { msg?: string }).msg : null))
      .filter(Boolean);
    return msgs.length ? msgs.join("; ") : null;
  }
  return null;
}

export const api = {
  register: (email: string, password: string) =>
    request<{ token: string; user: User }>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  login: (email: string, password: string) =>
    request<{ token: string; user: User }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  logout: () =>
    request<{ ok: boolean }>("/api/auth/logout", { method: "POST" }),

  me: () => request<{ user: User }>("/api/auth/me"),

  createPlan: (goal: string, template = "weekly") =>
    request<{ id: number; status: PlanStatus }>("/api/plans", {
      method: "POST",
      body: JSON.stringify({ goal, template }),
    }),

  listPlans: () => request<PlanListItem[]>("/api/plans"),

  getPlan: (id: number) => request<Plan>(`/api/plans/${id}`),

  deletePlan: (id: number) =>
    request<{ ok: boolean }>(`/api/plans/${id}`, { method: "DELETE" }),

  submitAnswers: (
    id: number,
    answers: { question_id: number; option?: string; other_text?: string }[]
  ) =>
    request<{ ok: boolean }>(`/api/plans/${id}/answers`, {
      method: "POST",
      body: JSON.stringify({ answers }),
    }),

  // Submit the learner-edited week-topic outline; starts full plan generation.
  finalizeOutline: (id: number, weeks: { theme: string }[]) =>
    request<{ ok: boolean; status: PlanStatus }>(`/api/plans/${id}/outline`, {
      method: "POST",
      body: JSON.stringify({ weeks }),
    }),

  retry: (id: number) =>
    request<{ ok: boolean }>(`/api/plans/${id}/retry`, { method: "POST" }),

  patchTask: (taskId: number, patch: Partial<Omit<Task, "id">>) =>
    request<{ ok: boolean }>(`/api/tasks/${taskId}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),

  deleteTask: (taskId: number) =>
    request<{ ok: boolean }>(`/api/tasks/${taskId}`, { method: "DELETE" }),

  // Build a temporary, self-retiring retrieval quiz for one week. Returns an
  // opaque token; open `quizUrl(token)` in a new tab to take it.
  generateQuiz: (weekId: number) =>
    request<{ token: string; url: string }>(`/api/weeks/${weekId}/quiz`, {
      method: "POST",
    }),

  quizUrl: (token: string) => `${API_BASE}/api/quiz/${token}`,

  createTask: (
    weekId: number,
    task: {
      title: string;
      description?: string;
      kind?: TaskKind;
      resource_url?: string;
      estimated_minutes?: number;
      day_index?: number;
    }
  ) =>
    request<{ ok: boolean; id: number }>(`/api/weeks/${weekId}/tasks`, {
      method: "POST",
      body: JSON.stringify(task),
    }),

  patchWeek: (weekId: number, patch: { theme?: string; summary?: string }) =>
    request<{ ok: boolean }>(`/api/weeks/${weekId}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),

  deleteWeek: (weekId: number) =>
    request<{ ok: boolean }>(`/api/weeks/${weekId}`, { method: "DELETE" }),

  createWeek: (
    planId: number,
    week: { after_week: number; theme: string; summary?: string }
  ) =>
    request<{ ok: boolean; id: number }>(`/api/plans/${planId}/weeks`, {
      method: "POST",
      body: JSON.stringify(week),
    }),

  chatHistory: (planId: number) =>
    request<ChatMessage[]>(`/api/plans/${planId}/chat`),

  attachmentUrl: (att: ChatAttachment) => `${API_BASE}${att.url}`,

  uploadAttachment: async (
    planId: number,
    file: File
  ): Promise<ChatAttachment> => {
    const form = new FormData();
    form.append("file", file);
    const res = await fetch(`${API_BASE}/api/plans/${planId}/chat/upload`, {
      method: "POST",
      headers: authHeaders(),
      body: form,
    });
    if (!res.ok) {
      let detail = res.statusText;
      try {
        detail = (await res.json()).detail ?? detail;
      } catch {
        /* keep statusText */
      }
      throw new Error(detail);
    }
    return res.json() as Promise<ChatAttachment>;
  },
};

export type CoachEvent =
  | { type: "delta"; content: string }
  | { type: "tool"; summary: string }
  | { type: "done"; changes: string[] }
  | { type: "error"; message: string };

/** Stream one coach turn over SSE; invokes onEvent per server event. */
export async function streamCoach(
  planId: number,
  message: string,
  onEvent: (e: CoachEvent) => void,
  options?: { attachment?: ChatAttachment; signal?: AbortSignal }
): Promise<void> {
  const res = await fetch(`${API_BASE}/api/plans/${planId}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({
      message,
      attachment: options?.attachment ?? null,
    }),
    signal: options?.signal,
  });
  await consumeSse(res, onEvent);
}

/** Ask the server for a proactive coach greeting (it decides if one is due). */
export async function streamNudge(
  planId: number,
  onEvent: (e: CoachEvent) => void
): Promise<void> {
  const res = await fetch(`${API_BASE}/api/plans/${planId}/chat/nudge`, {
    method: "POST",
    headers: authHeaders(),
  });
  await consumeSse(res, onEvent);
}

/** Download a plan as .docx. The endpoint needs the bearer token, so we fetch
 *  the blob with auth and trigger the download rather than using a bare link. */
export async function downloadExport(planId: number): Promise<void> {
  const res = await fetch(`${API_BASE}/api/plans/${planId}/export.docx`, {
    headers: authHeaders(),
  });
  if (!res.ok) {
    if (res.status === 401) {
      clearToken();
      onUnauthorized?.();
    }
    throw new Error("Could not export the plan.");
  }
  const disposition = res.headers.get("Content-Disposition") ?? "";
  const match = disposition.match(/filename="?([^"]+)"?/);
  const filename = match?.[1] ?? `coachera-plan-${planId}.docx`;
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

async function consumeSse(
  res: Response,
  onEvent: (e: CoachEvent) => void
): Promise<void> {
  if (!res.ok || !res.body) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail ?? detail;
    } catch {
      /* keep statusText */
    }
    throw new Error(detail);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const events = buffer.split("\n\n");
    buffer = events.pop() ?? "";
    for (const raw of events) {
      const line = raw.trim();
      if (!line.startsWith("data:")) continue;
      try {
        onEvent(JSON.parse(line.slice(5).trim()) as CoachEvent);
      } catch {
        /* skip malformed frame */
      }
    }
  }
}
