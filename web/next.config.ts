import type { NextConfig } from "next";

const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  // job ids live in /counsel/<id> URLs; don't hand them to other sites via Referer
  { key: "Referrer-Policy", value: "same-origin" },
  { key: "X-Frame-Options", value: "DENY" },
  // the parts of a content policy that need no nonce on Next's own inline scripts (spec 36)
  { key: "Content-Security-Policy", value: "frame-ancestors 'none'; base-uri 'self'; object-src 'none'; form-action 'self'" },
  // the photo flow uses <input capture>, which needs no camera permission
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=()" },
];

// One-container deploy (Dockerfile): the browser talks only to this Next server, which proxies /api to the FastAPI
// backend on the same machine. Same origin, so the HttpOnly session cookie stays first-party and CORS is not needed.
// Read at build time; local dev leaves it unset and calls the backend directly (NEXT_PUBLIC_API_URL).
const internalApi = process.env.AIN_INTERNAL_API;

// The Bangla voice (spec 39): Vercel gives each function only the files Next finds it needs. Next misses the model and the
// runtime's library, and would add the copies for other systems and for graphics cards; a function may weigh 250 MB.
const SPEAK = "/speak/**";
const RUNTIME = "./node_modules/onnxruntime-node/bin/napi-v6";

const nextConfig: NextConfig = {
  cacheComponents: true,
  poweredByHeader: false,
  // demos are often run with `npm run dev`; keep the floating dev badge off the screen
  devIndicators: false,
  partialPrefetching: true,
  // gzip would buffer the proxied server-sent events of a running analysis; the host compresses static files anyway
  compress: !internalApi,
  // the speaking route asks the same backend that /api goes to
  env: { AIN_INTERNAL_API: internalApi ?? "" },
  outputFileTracingIncludes: { [SPEAK]: ["./voice/bn-vits.onnx", `${RUNTIME}/linux/x64/libonnxruntime.so*`] },
  outputFileTracingExcludes: { [SPEAK]: [`${RUNTIME}/{darwin,win32,linux/arm64}/**`, `${RUNTIME}/linux/x64/*providers*`] },
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
  async rewrites() {
    return internalApi ? { beforeFiles: [{ source: "/api/:path*", destination: `${internalApi}/api/:path*` }], afterFiles: [], fallback: [] } : [];
  },
};

export default nextConfig;
