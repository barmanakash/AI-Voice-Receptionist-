import { NextResponse, type NextRequest } from "next/server";
import { cookies } from "next/headers";
import {
  BACKEND_URL,
  REFRESH_COOKIE,
  clearAuthCookies,
  clientIp,
  forwardedFor,
  isSameOrigin,
  setAuthCookies,
  type Tokens,
} from "@/lib/backend";

/**
 * POST /api/auth/login | register | logout
 * Talks to the FastAPI backend and keeps the returned tokens in httpOnly cookies.
 */
export async function POST(
  req: NextRequest,
  ctx: { params: Promise<{ action: string }> },
) {
  const { action } = await ctx.params;
  if (!isSameOrigin(req)) {
    return NextResponse.json({ detail: "Cross-site request blocked" }, { status: 403 });
  }
  const ip = clientIp(req); // the backend limits login attempts per address: use the user's, not ours

  if (action === "logout") {
    const store = await cookies();
    const refreshToken = store.get(REFRESH_COOKIE)?.value;
    if (refreshToken) {
      // Best effort: revoke the refresh token on the server too.
      await fetch(`${BACKEND_URL}/auth/logout`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...forwardedFor(ip) },
        body: JSON.stringify({ refresh_token: refreshToken }),
        cache: "no-store",
      }).catch(() => undefined);
    }
    await clearAuthCookies();
    return new NextResponse(null, { status: 204 });
  }

  if (action !== "login" && action !== "register") {
    return NextResponse.json({ detail: "Not found" }, { status: 404 });
  }

  let body: unknown;
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ detail: "Invalid request" }, { status: 400 });
  }

  let res: Response;
  try {
    res = await fetch(`${BACKEND_URL}/auth/${action}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...forwardedFor(ip) },
      body: JSON.stringify(body),
      cache: "no-store",
    });
  } catch {
    return NextResponse.json(
      { detail: "Cannot reach the server. Please try again in a moment." },
      { status: 502 },
    );
  }

  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: "Request failed" }));
    return NextResponse.json(error, { status: res.status });
  }

  await setAuthCookies((await res.json()) as Tokens);
  return NextResponse.json({ ok: true });
}
