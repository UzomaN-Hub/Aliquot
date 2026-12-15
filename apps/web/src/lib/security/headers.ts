/**
 * Security headers for every page (Stage 16, decision 062).
 *
 * - Content-Security-Policy: the browser runs and loads only what we list. Scripts and
 *   styles from our own origin (Next.js puts small inline scripts and styles in each
 *   page, so 'unsafe-inline' stays until nonces are added); images from us, data: (2FA
 *   QR codes) and blob: (report previews); PDFs shown in a frame from blob:; live
 *   updates straight to the API's origin (decision 036); nothing may frame us.
 * - HSTS: always HTTPS. nosniff: no guessing file types. Referrer: never the full
 *   address to other sites. Permissions-Policy: no camera, microphone, location.
 */
export type Header = { key: string; value: string };

export function contentSecurityPolicy(apiUrl: string, development: boolean): string {
  const api = new URL(apiUrl).origin;
  const directives: Record<string, string[]> = {
    "default-src": ["'self'"],
    "script-src": ["'self'", "'unsafe-inline'", ...(development ? ["'unsafe-eval'"] : [])],
    "style-src": ["'self'", "'unsafe-inline'"],
    "img-src": ["'self'", "data:", "blob:"],
    "font-src": ["'self'"],
    "connect-src": ["'self'", api, ...(development ? ["ws:", "wss:"] : [])],
    "frame-src": ["blob:"],
    "object-src": ["'none'"],
    "base-uri": ["'self'"],
    "form-action": ["'self'"],
    "frame-ancestors": ["'none'"],
  };
  return Object.entries(directives)
    .map(([name, values]) => `${name} ${values.join(" ")}`)
    .join("; ");
}

export function securityHeaders(apiUrl: string, development: boolean): Header[] {
  return [
    { key: "Content-Security-Policy", value: contentSecurityPolicy(apiUrl, development) },
    { key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains" },
    { key: "X-Content-Type-Options", value: "nosniff" },
    { key: "X-Frame-Options", value: "DENY" },
    { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
    {
      key: "Permissions-Policy",
      value: "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
    },
  ];
}
