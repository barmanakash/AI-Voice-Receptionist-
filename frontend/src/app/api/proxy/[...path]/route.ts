import { NextResponse, type NextRequest } from "next/server";
import { cookies } from "next/headers";
import {
  ACCESS_COOKIE,
  BACKEND_URL,
  clearAuthCookies,
  clientIp,
  forwardedFor,
  isSameOrigin,
  refreshTokens,
} from "@/lib/backend";

/**
 * /api/proxy/<backend path>  ->  FastAPI backend, with the Authorization header added from
 * the httpOnly cookie. If the access token is missing or rejected, it refreshes once and retries.
 *
 * The login/register/refresh/logout endpoints are NOT reachable through here
 * (use /api/auth/*), so tokens cannot leak through a proxied response.
 */

const SAFE_METHODS = new Set(["GET", "HEAD"]);
const FORWARDED_RESPONSE_HEADERS = ["content-type", "x-total-count"];

async function handle(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;

  if (path[0] === "auth" && path[1] !== "me") {
    return NextResponse.json({ detail: "Not found" }, { status: 404 });
  }
  if (!SAFE_METHODS.has(req.method) && !isSameOrigin(req)) {
    return NextResponse.json({ detail: "Cross-site request blocked" }, { status: 403 });
  }

  const url = `${BACKEND_URL}/${path.map(encodeURIComponent).join("/")}${req.nextUrl.search}`;
  const body = SAFE_METHODS.has(req.method) ? undefined : await req.arrayBuffer();
  const contentType = req.headers.get("content-type");
  const ip = clientIp(req); // so the backend rate-limits each user separately, not the whole site

  const forward = (token: string) =>
    fetch(url, {
      method: req.method,
      headers: {
        ...(contentType ? { "Content-Type": contentType } : {}),
        ...forwardedFor(ip),
        Authorization: `Bearer ${token}`,
      },
      body,
      cache: "no-store",
    });

  const store = await cookies();
  let token = store.get(ACCESS_COOKIE)?.value;
  if (!token) {
    token = (await refreshTokens(ip))?.access_token;
  }
  if (!token) {
    return NextResponse.json({ detail: "Not authenticated" }, { status: 401 });
  }

  let upstream: Response;
  try {
    upstream = await forward(token);
    if (upstream.status === 401) {
      const fresh = await refreshTokens(ip);
      if (!fresh) {
        await clearAuthCookies();
        return NextResponse.json({ detail: "Not authenticated" }, { status: 401 });
      }
      upstream = await forward(fresh.access_token);
    }
  } catch {
    return NextResponse.json(
      { detail: "Cannot reach the server. Please try again in a moment." },
      { status: 502 },
    );
  }

  const headers = new Headers();
  for (const name of FORWARDED_RESPONSE_HEADERS) {
    const value = upstream.headers.get(name);
    if (value) headers.set(name, value);
  }
  const noBody = upstream.status === 204 || upstream.status === 304;
  return new NextResponse(noBody ? null : upstream.body, {
    status: upstream.status,
    headers,
  });
}

export { handle as GET, handle as POST, handle as PUT, handle as PATCH, handle as DELETE };
