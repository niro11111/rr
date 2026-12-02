"use client";

export class ApiError extends Error {
  status: number;
  code: string;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

const WS_KEY = "nexus.workspace";

export function getWorkspaceId(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(WS_KEY);
}

export function setWorkspaceId(id: string | null) {
  if (id) window.localStorage.setItem(WS_KEY, id);
  else window.localStorage.removeItem(WS_KEY);
}

type Opts = { method?: string; body?: unknown; form?: FormData; headers?: Record<string, string> };

export async function api<T = any>(path: string, opts: Opts = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json", ...(opts.headers ?? {}) };
  const ws = getWorkspaceId();
  if (ws) headers["X-Workspace-Id"] = ws;
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.body);
  }
  const res = await fetch(`/api/v1${path}`, { method: opts.method ?? (body ? "POST" : "GET"), headers, body, credentials: "same-origin" });
  if (res.status === 401 && typeof window !== "undefined" && !path.startsWith("/auth/")) {
    window.dispatchEvent(new Event("nexus:unauthorized"));
  }
  const ct = res.headers.get("content-type") ?? "";
  if (!res.ok) {
    let code = "error";
    let message = res.statusText;
    if (ct.includes("json")) {
      const j = await res.json().catch(() => null);
      code = j?.error?.code ?? code;
      message = j?.error?.message ?? (typeof j?.detail === "string" ? j.detail : JSON.stringify(j?.detail ?? message));
    }
    throw new ApiError(res.status, code, message);
  }
  if (ct.includes("json")) return res.json();
  return (await res.text()) as T;
}

export const post = <T = any>(path: string, body?: unknown, headers?: Record<string, string>) => api<T>(path, { method: "POST", body, headers });
export const patch = <T = any>(path: string, body: unknown) => api<T>(path, { method: "PATCH", body });

export function errorText(e: unknown): string {
  if (e instanceof ApiError) {
    const map: Record<number, string> = {
      401: "נדרשת התחברות",
      403: "אין לך הרשאה לפעולה זו",
      404: "לא נמצא",
      409: "התנגשות: ",
      415: "סוג תוכן לא נתמך",
      422: "קלט לא תקין: ",
      429: "יותר מדי בקשות — נסה שוב בעוד דקה",
    };
    const prefix = map[e.status];
    if (prefix && prefix.endsWith(": ")) return prefix + e.message;
    return prefix ?? e.message;
  }
  return e instanceof Error ? e.message : String(e);
}
