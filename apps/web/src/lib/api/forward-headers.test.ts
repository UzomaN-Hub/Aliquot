import { describe, expect, it } from "vitest";

import { CLIENT_IP_HEADER, PROXY_SECRET_HEADER, forwardHeaders } from "./forward-headers";

describe("forwardHeaders (decision 026)", () => {
  it("passes Vercel's visitor IP on with the secret", () => {
    const out = forwardHeaders(new Headers({ "x-real-ip": "203.0.113.9" }), "s3cret");
    expect(out.get(CLIENT_IP_HEADER)).toBe("203.0.113.9");
    expect(out.get(PROXY_SECRET_HEADER)).toBe("s3cret");
  });

  it("replaces anything a browser tried to send", () => {
    const forged = new Headers({
      "x-real-ip": "203.0.113.9",
      [CLIENT_IP_HEADER]: "6.6.6.6",
      [PROXY_SECRET_HEADER]: "guessed",
    });
    const out = forwardHeaders(forged, "s3cret");
    expect(out.get(CLIENT_IP_HEADER)).toBe("203.0.113.9");
    expect(out.get(PROXY_SECRET_HEADER)).toBe("s3cret");
  });

  it("falls back to the first x-forwarded-for entry", () => {
    const out = forwardHeaders(new Headers({ "x-forwarded-for": "198.51.100.4, 10.0.0.1" }), "s");
    expect(out.get(CLIENT_IP_HEADER)).toBe("198.51.100.4");
  });

  it("without a secret (local, CI) forwards neither, and strips forged ones", () => {
    const forged = new Headers({ [CLIENT_IP_HEADER]: "6.6.6.6", [PROXY_SECRET_HEADER]: "x" });
    const out = forwardHeaders(forged, undefined);
    expect(out.has(CLIENT_IP_HEADER)).toBe(false);
    expect(out.has(PROXY_SECRET_HEADER)).toBe(false);
  });

  it("keeps every other header", () => {
    const out = forwardHeaders(
      new Headers({ authorization: "Bearer t", "x-real-ip": "1.2.3.4" }),
      "s",
    );
    expect(out.get("authorization")).toBe("Bearer t");
  });
});
