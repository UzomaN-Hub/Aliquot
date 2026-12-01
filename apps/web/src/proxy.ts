import { NextResponse, type NextRequest } from "next/server";

import { forwardHeaders } from "@/lib/api/forward-headers";

/**
 * Runs before the /api/v1 rewrite (next.config.ts, decision 003) and adds the
 * visitor's real IP and the proxy secret for the API's rate limits (decision 026).
 * Read from process.env here, not serverConfig: the secret is optional and only
 * the proxy needs it.
 */
export function proxy(request: NextRequest) {
  return NextResponse.next({
    request: { headers: forwardHeaders(request.headers, process.env.PROXY_SECRET) },
  });
}

export const config = { matcher: "/api/v1/:path*" };
