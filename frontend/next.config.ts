import type { NextConfig } from "next";

// The browser only ever talks to the Next.js server (same origin). Next proxies
// API and upload traffic to the FastAPI backend, so there is no cross-origin
// request (no CORS) and nothing host-specific to edit when deploying: in both
// local dev and on the server the backend sits on the same machine at :8000.
// Override BACKEND_ORIGIN only if the backend ever runs on a different host.
const BACKEND_ORIGIN = process.env.BACKEND_ORIGIN ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  // Allow the dev server to accept requests proxied from this host (Tailscale IP).
  // Next blocks cross-origin dev requests by default; list extra hostnames here.
  allowedDevOrigins: ["100.100.84.106"],
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${BACKEND_ORIGIN}/api/:path*` },
      { source: "/uploads/:path*", destination: `${BACKEND_ORIGIN}/uploads/:path*` },
    ];
  },
};

export default nextConfig;
