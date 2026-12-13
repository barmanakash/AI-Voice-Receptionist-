import "server-only";
import { cookies } from "next/headers";
import type { NextRequest } from "next/server";

/**
 * Server-side helpers (never bundled for the browser).
 *
 * The browser never sees the API tokens. The Next.js server keeps them in httpOnly cookies
 * and adds the Authorization header when it forwards requests to the FastAPI backend.
 */

export const BACKEND_URL = (process.env.BACKEND_URL ?? "http://localhost:8000").replace(/\/$/, "");
export const ACCESS_COOKIE = "avr_access";
export const REFRESH_COOKIE = "avr_refresh";
const REFRESH_MAX_AGE_SECONDS = 14 * 24 * 3600; // keep in step with JWT_REFRESH_TTL_DAYS

export type Tokens = {
  access_token: string;
  refresh_token: string;
  expires_in: number;
};

export async function setAuthCookies(tokens: Tokens): Promise<void> {
  const store = await cookies();
  const base = {
    httpOnly: true,
    sameSite: "lax" as const,
    secure: process.env.NODE_ENV === "production",
    path: "/",
  };
  // The access cookie expires together with the access token.
  store.set(ACCESS_COOKIE, tokens.access_token, { ...base, maxAge: tokens.expires_in });
  store.set(REFRESH_COOKIE, tokens.refresh_token, { ...base, maxAge: REFRESH_MAX_AGE_SECONDS });
}

export async function clearAuthCookies(): Promise<void> {
  const store = await cookies();
  store.delete(ACCESS_COOKIE);
  store.delete(REFRESH_COOKIE);
}

/**
 * Refresh tokens rotate: using the same one twice makes the backend revoke the whole session.
 * Several requests can notice an expired access token at the same moment, so they share ONE
 * refresh call per refresh token (and reuse its result briefly, until the browser has stored
 * the new cookie). Works for a single Next.js server process.
 */
const inflight = new Map<string, Promise<Tokens | null>>();

/**
 * The real address of the person using the browser, as set by Nginx (X-Forwarded-For) in
 * production. The backend rate-limits per address, so without this every user would look like the
 * Next.js server and share ONE limit. Only IP-looking text is accepted; null when unknown (dev).
 */
export function clientIp(req: NextRequest): string | null {
  const forwarded = req.headers.get("x-forwarded-for")?.split(",")[0]?.trim();
  const candidate = forwarded || req.headers.get("x-real-ip")?.trim() || "";
  return /^[0-9a-fA-F:.]{3,45}$/.test(candidate) ? candidate : null;
}

export function forwardedFor(ip: string | null | undefined): Record<string, string> {
  return ip ? { "X-Forwarded-For": ip } : {};
}

async function callRefresh(refreshToken: string, ip?: string | null): Promise<Tokens | null> {
  try {
    const res = await fetch(`${BACKEND_URL}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...forwardedFor(ip) },
      body: JSON.stringify({ refresh_token: refreshToken }),
      cache: "no-store",
    });
    if (!res.ok) return null;
    return (await res.json()) as Tokens;
  } catch {
    return null;
  }
}

export async function refreshTokens(ip?: string | null): Promise<Tokens | null> {
  const store = await cookies();
  const refreshToken = store.get(REFRESH_COOKIE)?.value;
  if (!refreshToken) return null;

  let pending = inflight.get(refreshToken);
  if (!pending) {
    pending = callRefresh(refreshToken, ip);
    inflight.set(refreshToken, pending);
    setTimeout(() => inflight.delete(refreshToken), 30_000);
  }
  const tokens = await pending;
  if (tokens) {
    await setAuthCookies(tokens);
  } else {
    await clearAuthCookies();
  }
  return tokens;
}

/** Cross-site request check for state-changing requests (cookies are also SameSite=Lax). */
export function isSameOrigin(req: NextRequest): boolean {
  const origin = req.headers.get("origin");
  if (!origin) return true; // non-browser client: it has no cookies to abuse
  const host = req.headers.get("x-forwarded-host") ?? req.headers.get("host");
  try {
    return new URL(origin).host === host;
  } catch {
    return false;
  }
}
