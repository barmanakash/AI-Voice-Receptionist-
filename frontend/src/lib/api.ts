/** Client-side helpers for talking to the Next.js server (which forwards to the backend). */

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** Turn FastAPI error bodies into one readable sentence. */
export function detailToMessage(detail: unknown): string {
  if (typeof detail === "string" && detail) return detail;
  if (Array.isArray(detail)) {
    const parts = detail
      .map((item) => (item && typeof item === "object" && "msg" in item ? String(item.msg) : null))
      .filter((m): m is string => Boolean(m));
    if (parts.length) return parts.join("; ");
  }
  if (detail && typeof detail === "object" && "message" in detail) {
    const { message, missing } = detail as { message: unknown; missing?: unknown };
    const base = typeof message === "string" ? message : "Request failed";
    return Array.isArray(missing) && missing.length ? `${base} (missing: ${missing.join(", ")})` : base;
  }
  return "Something went wrong. Please try again.";
}

async function readError(res: Response): Promise<ApiError> {
  const body = await res.json().catch(() => null);
  return new ApiError(res.status, detailToMessage(body?.detail));
}

/** Call a protected backend endpoint, e.g. api("/auth/me"). Redirects to /login when signed out. */
export async function api<T>(
  path: string,
  options: { method?: string; json?: unknown } = {},
): Promise<T> {
  const res = await fetch(`/api/proxy${path}`, {
    method: options.method ?? (options.json !== undefined ? "POST" : "GET"),
    headers: options.json !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: options.json !== undefined ? JSON.stringify(options.json) : undefined,
  });

  if (res.status === 401 && typeof window !== "undefined") {
    window.location.assign("/login");
    throw new ApiError(401, "Please sign in again.");
  }
  if (!res.ok) throw await readError(res);
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T);
}

/** A list endpoint that reports its total in the X-Total-Count header (e.g. GET /calls). */
export async function apiPaged<T>(path: string): Promise<{ items: T[]; total: number }> {
  const res = await fetch(`/api/proxy${path}`);
  if (res.status === 401 && typeof window !== "undefined") {
    window.location.assign("/login");
    throw new ApiError(401, "Please sign in again.");
  }
  if (!res.ok) throw await readError(res);
  const items = (await res.json()) as T[];
  const total = Number(res.headers.get("X-Total-Count"));
  return { items, total: Number.isFinite(total) && total >= items.length ? total : items.length };
}

/** Upload one file as multipart form data (the browser sets the boundary itself). */
export async function apiUpload<T>(path: string, file: File): Promise<T> {
  const body = new FormData();
  body.append("file", file);
  const res = await fetch(`/api/proxy${path}`, { method: "POST", body });
  if (res.status === 401 && typeof window !== "undefined") {
    window.location.assign("/login");
    throw new ApiError(401, "Please sign in again.");
  }
  if (!res.ok) throw await readError(res);
  return (await res.json()) as T;
}

/** login / register / logout. Never redirects (a wrong password is a normal 401). */
export async function authRequest(
  action: "login" | "register" | "logout",
  json?: unknown,
): Promise<void> {
  const res = await fetch(`/api/auth/${action}`, {
    method: "POST",
    headers: json !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: json !== undefined ? JSON.stringify(json) : undefined,
  });
  if (!res.ok) throw await readError(res);
}
