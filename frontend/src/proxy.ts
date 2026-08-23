import { NextRequest, NextResponse } from "next/server";

const PUBLIC_ADMIN_PATHS = ["/admin/login", "/admin/register"];

// Presence-only gate: redirects to login when the session cookie is absent.
// The backend (require_authenticated / require_admin) remains the
// authoritative check on every real request — this just stops protected
// pages from loading their shell while logged out.
export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;

  const isAdmin = pathname.startsWith("/admin");
  const isChat  = pathname.startsWith("/chat");
  if (!isAdmin && !isChat) return NextResponse.next();

  if (isAdmin && PUBLIC_ADMIN_PATHS.some((p) => pathname.startsWith(p))) {
    return NextResponse.next();
  }

  const token = request.cookies.get("admin_token")?.value;
  if (token) return NextResponse.next();

  const loginPath = isAdmin ? "/admin/login" : "/login";
  const next = encodeURIComponent(pathname + search);
  return NextResponse.redirect(new URL(`${loginPath}?next=${next}`, request.url));
}

export const config = {
  matcher: ["/admin/:path*", "/chat/:path*"],
};
