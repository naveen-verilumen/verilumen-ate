import path from "node:path";
import type { NextConfig } from "next";
import { PHASE_DEVELOPMENT_SERVER } from "next/constants";

/**
 * On Vercel, set API_PROXY_TARGET + NEXT_PUBLIC_API_BASE_URL=/api so the
 * browser talks same-origin (avoids CORS / "Failed to fetch" to Render).
 * Electron / offline builds use standalone output + local ate_backend.
 */
const apiProxyTarget = (process.env.API_PROXY_TARGET || "").replace(/\/$/, "");
const electronBuild =
  process.env.ELECTRON_BUILD === "1" || process.env.VERILUMEN_OFFLINE === "1";
const dockerBuild = process.env.DOCKER_BUILD === "1";

export default function nextConfig(phase: string): NextConfig {
  const isDev = phase === PHASE_DEVELOPMENT_SERVER;
  return {
    // Keep dev server chunks separate from production `.next` so running `next build`
    // cannot break a live `next dev` process with missing chunk errors.
    distDir: isDev ? ".next-dev" : ".next",
    ...(electronBuild || dockerBuild
      ? { output: "standalone" as const }
      : {}),
    eslint: {
      ignoreDuringBuilds: true,
    },
    typescript: {
      ignoreBuildErrors: true,
    },
    // Keeps standalone output flat (server.js at its root) instead of nesting it
    // under tools/ate_frontend because of the repo-level lockfile.
    ...(electronBuild || dockerBuild ? { outputFileTracingRoot: path.resolve(process.cwd()) } : {}),
    ...(electronBuild || dockerBuild ? { images: { unoptimized: true } } : {}),
    async rewrites() {
      // Local / Docker traffic must use the route handler so it can attach the
      // internal X-Verilumen-Auth credential, forward uploads and honor runtime targets.
      if (
        dockerBuild ||
        !apiProxyTarget ||
        /^https?:\/\/(localhost|127\.0\.0\.1)(:|$)/i.test(apiProxyTarget)
      ) {
        return [];
      }
      return [
        {
          source: "/api/:path*",
          destination: `${apiProxyTarget}/api/:path*`,
        },
      ];
    },
  };
}
