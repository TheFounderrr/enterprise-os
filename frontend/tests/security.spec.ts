import { expect, test } from "@playwright/test";

test("production document CSP permits hydration and sends a fresh nonce", async ({ page }) => {
  const response = await page.goto("/");
  const policy = response?.headers()["content-security-policy"] ?? "";
  const nonce = policy.match(/'nonce-([^']+)'/)?.[1];
  expect(nonce).toBeTruthy();
  expect(policy).toContain("frame-ancestors 'none'");
  expect(policy).not.toContain("'unsafe-eval'");
  expect(response?.headers()["referrer-policy"]).toBe("no-referrer");
  expect(response?.headers()["cache-control"]).toContain("no-store");
  await expect(page.getByLabel("Email")).toBeVisible();
  expect(await page.locator("script[nonce]").first().evaluate((script: HTMLScriptElement) => script.nonce))
    .toBe(nonce);
  const next = await page.reload();
  expect(next?.headers()["content-security-policy"]).not.toContain(`'nonce-${nonce}'`);
});
