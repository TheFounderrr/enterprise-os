import { expect, test } from "@playwright/test";
import { randomBytes } from "node:crypto";
import { NextRequest } from "next/server";
import { POST } from "../app/api/[...path]/route";

test("demo edge only forwards bounded requests to the configured origin", async () => {
  const origin = "https://workspace.example.com";
  const backend = "https://workspace-demo.onrender.com";
  const key = randomBytes(32).toString("hex");
  const settings = { DEMO_PROXY: "1", VERCEL: "1", VERCEL_ENV: "production",
    DEMO_ORIGIN: origin, DEMO_BACKEND: backend, DEMO_EDGE_KEY: key };
  const original = new Map(Object.keys(settings).map(name => [name, process.env[name]]));
  const originalFetch = globalThis.fetch;
  let calls = 0;
  try {
    Object.assign(process.env, settings);
    globalThis.fetch = async (input, options) => {
      calls++;
      expect(input).toBe(`${backend}/api/work`);
      expect(options?.redirect).toBe("manual");
      const headers = new Headers(options?.headers);
      expect(headers.get("x-enterprise-demo-edge")).toBe(key);
      expect(headers.get("x-enterprise-client-ip")).toBe("192.0.2.20");
      expect(headers.has("authorization")).toBe(false);
      return new Response("{}", { headers: [["Set-Cookie", "first=1"], ["Set-Cookie", "second=2"],
        ["x-enterprise-demo-edge", key]] });
    };
    const request = (headers: HeadersInit, body = "{}") => new NextRequest(`${origin}/api/work`, {
      method: "POST", headers, body,
    });
    expect((await POST(request({ "x-vercel-forwarded-for": "192.0.2.20, 192.0.2.21" }))).status).toBe(403);
    expect((await POST(request({ "x-vercel-forwarded-for": "192.0.2.20" }, "x".repeat(1024 * 1024 + 1)))).status)
      .toBe(413);
    const response = await POST(request({ "x-vercel-forwarded-for": "192.0.2.20",
      "x-enterprise-demo-edge": "discard", "x-enterprise-client-ip": "discard", authorization: "discard" }));
    expect(response.status).toBe(200);
    expect(response.headers.getSetCookie()).toEqual(["first=1", "second=2"]);
    expect(response.headers.has("x-enterprise-demo-edge")).toBe(false);
    expect(calls).toBe(1);
  } finally {
    globalThis.fetch = originalFetch;
    for (const [name, value] of original) {
      if (value === undefined) delete process.env[name];
      else process.env[name] = value;
    }
  }
});

for (const path of ["/", "/workspace"]) test("production document CSP permits hydration and sends a fresh nonce on " + path, async ({ page }) => {
  const response = await page.goto(path);
  const policy = response?.headers()["content-security-policy"] ?? "";
  const nonce = policy.match(/'nonce-([^']+)'/)?.[1];
  expect(nonce).toBeTruthy();
  expect(policy).toContain("frame-ancestors 'none'");
  expect(policy).not.toContain("'unsafe-eval'");
  expect(response?.headers()["referrer-policy"]).toBe("no-referrer");
  expect(response?.headers()["cache-control"]).toContain("no-store");
  if (path === "/") await expect(page.getByRole("button", {name:/Change theme/})).toBeVisible();
  else await expect(page.getByLabel("Email")).toBeVisible();
  expect(await page.locator("script[nonce]").first().evaluate((script: HTMLScriptElement) => script.nonce))
    .toBe(nonce);
  const next = await page.reload();
  expect(next?.headers()["content-security-policy"]).not.toContain(`'nonce-${nonce}'`);
});
