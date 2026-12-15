import { describe, expect, it } from "vitest";

import { contentSecurityPolicy, securityHeaders } from "./headers";

describe("security headers (decision 062)", () => {
  it("nothing may frame us; only our origin and the API are reachable", () => {
    const csp = contentSecurityPolicy("https://api.example.com/", false);
    expect(csp).toContain("frame-ancestors 'none'");
    expect(csp).toContain("connect-src 'self' https://api.example.com");
    expect(csp).toContain("object-src 'none'");
    expect(csp).toContain("frame-src blob:"); // report previews
    expect(csp).not.toContain("unsafe-eval"); // production
  });

  it("development allows what next dev needs, production doesn't", () => {
    expect(contentSecurityPolicy("http://127.0.0.1:8000", true)).toContain("'unsafe-eval'");
  });

  it("sends HSTS, nosniff, no framing, a careful referrer, no camera or location", () => {
    const names = securityHeaders("https://api.example.com", false).map((h) => h.key);
    expect(names).toEqual([
      "Content-Security-Policy",
      "Strict-Transport-Security",
      "X-Content-Type-Options",
      "X-Frame-Options",
      "Referrer-Policy",
      "Permissions-Policy",
    ]);
  });
});
