/**
 * Headers the same-origin proxy adds to every /api/v1 request (decision 026).
 *
 * Behind Vercel and Render, the API's own view of "who is calling" is a proxy's
 * address, shared by everyone. Vercel itself knows the visitor's real IP and sets
 * `x-real-ip` (overwriting anything the browser sent). We pass it on with a shared
 * secret, so the API believes the IP only when the request really came through us.
 * A browser can't forge these: we always remove any it sent first.
 */
export const CLIENT_IP_HEADER = "x-aliquot-client-ip";
export const PROXY_SECRET_HEADER = "x-aliquot-proxy-secret";

export function forwardHeaders(incoming: Headers, secret: string | undefined): Headers {
  const headers = new Headers(incoming);
  headers.delete(CLIENT_IP_HEADER);
  headers.delete(PROXY_SECRET_HEADER);
  if (!secret) return headers; // local dev and CI: the API uses the direct connection

  const ip = incoming.get("x-real-ip") ?? incoming.get("x-forwarded-for")?.split(",")[0]?.trim();
  if (ip) {
    headers.set(CLIENT_IP_HEADER, ip);
    headers.set(PROXY_SECRET_HEADER, secret);
  }
  return headers;
}
