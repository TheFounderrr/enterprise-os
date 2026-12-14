import { isIP } from "node:net";
import type { NextRequest } from "next/server";

const limit = 1024 * 1024;
const requestHeaders = ["origin", "referer", "cookie", "content-type", "x-csrf-token",
  "x-csrf-bootstrap", "idempotency-key", "x-request-revision"];
const responseHeaders = ["content-type", "content-security-policy", "strict-transport-security",
  "x-frame-options", "x-content-type-options", "referrer-policy", "permissions-policy", "x-request-id",
  "retry-after", "content-disposition"];

function reject(status: number) {
  return Response.json({detail: "Demo request unavailable"}, {status, headers: {"Cache-Control": "no-store"}});
}

async function proxy(request: NextRequest) {
  if (process.env.DEMO_PROXY !== "1") return reject(404);
  const origin = process.env.DEMO_ORIGIN;
  const backend = process.env.DEMO_BACKEND;
  const key = process.env.DEMO_EDGE_KEY;
  if (process.env.VERCEL !== "1" || process.env.VERCEL_ENV !== "production"
      || !/^https:\/\/[a-z0-9-]+\.onrender\.com$/.test(backend || "")
      || !/^[a-f0-9]{64}$/.test(key || "") || !origin || request.nextUrl.origin !== origin) return reject(403);
  const ip = request.headers.get("x-vercel-forwarded-for") || "";
  if (!isIP(ip)) return reject(403);
  const length = request.headers.get("content-length");
  if (length !== null && !/^\d{1,20}$/.test(length)) return reject(400);
  if (length !== null && Number(length) > limit) return reject(413);
  const headers = new Headers();
  for (const name of requestHeaders) {
    const value = request.headers.get(name);
    if (value !== null) headers.set(name, value);
  }
  headers.set("x-forwarded-proto", "https");
  headers.set("x-enterprise-client-ip", ip);
  headers.set("x-enterprise-demo-edge", key!);
  const chunks: Uint8Array[] = [];
  let size = 0;
  try {
    if (request.body) {
      const reader = request.body.getReader();
      for (;;) {
        const {done, value} = await reader.read();
        if (done) break;
        size += value.byteLength;
        if (size > limit) {
          void reader.cancel().catch(() => {});
          return reject(413);
        }
        chunks.push(value);
      }
    }
    const upstream = await fetch(backend + request.nextUrl.pathname + request.nextUrl.search, {
      method: request.method, headers, body: request.body ? Buffer.concat(chunks) : undefined,
      cache: "no-store", redirect: "manual",
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(20_000)]),
    });
    if (upstream.status >= 300 && upstream.status < 400) {
      void upstream.body?.cancel().catch(() => {});
      return reject(502);
    }
    const result = new Headers({"Cache-Control": "no-store"});
    for (const name of responseHeaders) {
      const value = upstream.headers.get(name);
      if (value !== null) result.set(name, value);
    }
    for (const value of upstream.headers.getSetCookie()) result.append("set-cookie", value);
    return new Response(upstream.body, {status: upstream.status, headers: result});
  } catch (error) {
    return reject(error instanceof DOMException && error.name === "TimeoutError" ? 504 : 502);
  }
}

export const dynamic = "force-dynamic";
export const maxDuration = 30;
export {proxy as GET, proxy as HEAD, proxy as POST, proxy as PUT, proxy as PATCH, proxy as DELETE, proxy as OPTIONS};
