import { NextResponse, type NextRequest } from "next/server";

/**
 * Page-level redirects only. This is a convenience, NOT the security boundary:
 * every API call is authorised by the backend, which checks the token on each request.
 */
export function middleware(req: NextRequest) {
  const signedIn = Boolean(req.cookies.get("avr_refresh")?.value);
  const { pathname } = req.nextUrl;

  if (pathname.startsWith("/dashboard") && !signedIn) {
    return NextResponse.redirect(new URL("/login", req.url));
  }
  if ((pathname === "/login" || pathname === "/register") && signedIn) {
    return NextResponse.redirect(new URL("/dashboard", req.url));
  }
  return NextResponse.next();
}

export const config = { matcher: ["/dashboard/:path*", "/login", "/register"] };
