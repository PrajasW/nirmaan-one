import { NextResponse, type NextRequest } from "next/server";
import { getSessionCookie } from "better-auth/cookies";

/** Cheap cookie check at the edge; real session validation happens server-side. */
export function middleware(req: NextRequest) {
  if (!getSessionCookie(req)) {
    const url = new URL("/login", req.url);
    return NextResponse.redirect(url);
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!api|login|signup|_next|favicon.ico|.*\\.(?:svg|png|jpg|ico)$).*)"],
};
