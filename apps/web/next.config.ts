import type { NextConfig } from "next";

import { serverConfig } from "./src/lib/config";
import { securityHeaders } from "./src/lib/security/headers";

const nextConfig: NextConfig = {
  cacheComponents: true,
  experimental: {
    // Off (decision 022): on Vercel the restored build cache once served the OLD
    // compiled globals.css with the new pages, so new classes had no styles.
    // A slower build that is always right beats a fast one that can be stale.
    turbopackFileSystemCacheForBuild: false,
  },
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  poweredByHeader: false,
  // Every page (decision 062). The patient result page sends no referrer at all.
  async headers() {
    const development = process.env.NODE_ENV === "development";
    return [
      { source: "/:path*", headers: securityHeaders(serverConfig.API_URL, development) },
      { source: "/r", headers: [{ key: "Referrer-Policy", value: "no-referrer" }] },
    ];
  },
  // Same-origin proxy (decision 003): the browser calls /api/v1/* here,
  // Next.js forwards it to the FastAPI service's /v1/*.
  async rewrites() {
    return [{ source: "/api/v1/:path*", destination: `${serverConfig.API_URL}/v1/:path*` }];
  },
};

export default nextConfig;
