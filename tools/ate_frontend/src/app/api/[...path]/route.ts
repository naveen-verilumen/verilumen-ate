import { NextRequest, NextResponse } from "next/server";


/**
 * Same-origin API proxy: browser /api/* → local ate_backend on 127.0.0.1:8000.
 * Fail closed when the hub is unavailable.
 */
const DEFAULT_TARGET = "http://127.0.0.1:8000";
const MULTI_CLIENT = process.env.VERILUMEN_MULTI_CLIENT === "1";
const rawTarget = (process.env.API_PROXY_TARGET || DEFAULT_TARGET).replace(/\/$/, "");
const TARGET =
  MULTI_CLIENT && /^https?:\/\/[a-z0-9.-]+(:\d{1,5})?$/i.test(rawTarget)
    ? rawTarget
    : /^https?:\/\/(127\.0\.0\.1|localhost)(:|\/|$)/i.test(rawTarget)
      ? rawTarget
      : DEFAULT_TARGET;

const ALLOWED_HOSTS = (process.env.VERILUMEN_ALLOWED_HOSTS || "")
  .split(",")
  .map((h) => h.trim().toLowerCase())
  .filter(Boolean);

function isAllowedHost(host: string | undefined): host is string {
  if (!host) return false;
  if (/^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$/.test(host)) return true;
  if (!MULTI_CLIENT) return false;
  if (!/^[a-z0-9.-]+(:\d{1,5})?$/.test(host)) return false;
  if (ALLOWED_HOSTS.length === 0 || ALLOWED_HOSTS.includes("*")) return true;
  const hostOnly = host.replace(/:\d+$/, "");
  return ALLOWED_HOSTS.includes(host) || ALLOWED_HOSTS.includes(hostOnly);
}

async function proxy(req: NextRequest, pathSegments: string[]) {
  const host = (req.headers.get("x-forwarded-host") || req.headers.get("host"))
    ?.split(",")[0]
    ?.trim()
    ?.toLowerCase();
  const origin = req.headers.get("origin");
  if (!isAllowedHost(host) ||
      (origin && origin !== "http://" + host && origin !== "https://" + host) ||
      req.headers.get("sec-fetch-site") === "cross-site" ||
      pathSegments.some(p => p === "." || p === ".." || /[\\/?#%]/.test(p))) {
    return NextResponse.json(
      { detail: MULTI_CLIENT ? "Origin or host not allowed." : "Local dashboard only." },
      { status: 403 },
    );
  }
  const path = pathSegments.map(encodeURIComponent).join("/");
  const url = `${TARGET}/api/${path}${req.nextUrl.search}`;

  const headers = new Headers();
  if (path === "mcp/copilot" && req.method === "POST") {
    const modelKey = req.headers.get("x-ate-model-key");
    if (modelKey) headers.set("x-ate-model-key", modelKey);
  }
  const auth = req.headers.get("authorization");
  if (auth) headers.set("authorization", auth);
  const contentType = req.headers.get("content-type");
  if (contentType) headers.set("content-type", contentType);
  const accept = req.headers.get("accept");
  if (accept) headers.set("accept", accept);
  const forwardedFor = req.headers.get("x-forwarded-for");
  if (forwardedFor) headers.set("x-forwarded-for", forwardedFor);

  const internalToken = process.env.VERILUMEN_AUTH_TOKEN;
  if (internalToken) headers.set("x-verilumen-auth", internalToken);

  const init: RequestInit = {
    method: req.method,
    headers,
    cache: "no-store",
    redirect: "manual",
  };

  if (req.method !== "GET" && req.method !== "HEAD") {
    init.body = await req.arrayBuffer();
  }

  let upstream: Response;
  try {
    upstream = await fetch(url, init);
  } catch {
    return NextResponse.json(
      {
        detail: path.startsWith("mcp/") ? "MCP backend unavailable." :
          MULTI_CLIENT ? "ATE backend unreachable." : "Local ATE backend unreachable at http://127.0.0.1:8000.",
      },
      { status: 502 },
    );
  }

  const out = new Headers();
  for (const key of ["content-disposition", "cache-control", "x-content-type-options"]) {
    const value = upstream.headers.get(key);
    if (value) out.set(key, value);
  }
  const ct = upstream.headers.get("content-type");
  if (ct) out.set("content-type", ct);

  return new NextResponse(upstream.body, {
    status: upstream.status,
    headers: out,
  });
}

type Ctx = { params: Promise<{ path: string[] }> };

export async function GET(req: NextRequest, ctx: Ctx) {
  const { path } = await ctx.params;
  return proxy(req, path);
}

export async function POST(req: NextRequest, ctx: Ctx) {
  const { path } = await ctx.params;
  return proxy(req, path);
}

export async function PUT(req: NextRequest, ctx: Ctx) {
  const { path } = await ctx.params;
  return proxy(req, path);
}

export async function PATCH(req: NextRequest, ctx: Ctx) {
  const { path } = await ctx.params;
  return proxy(req, path);
}

export async function DELETE(req: NextRequest, ctx: Ctx) {
  const { path } = await ctx.params;
  return proxy(req, path);
}
