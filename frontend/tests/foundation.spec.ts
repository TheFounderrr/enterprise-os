import { expect, test } from "@playwright/test";

test("saved theme applies before hydration with the document nonce", async ({page}) => {
  await page.addInitScript(() => localStorage.setItem("enterprise-theme", "light"));
  await page.route("**/_next/static/**/*.js*", route => route.abort());
  const response = await page.goto("/workspace");
  const nonce = response?.headers()["content-security-policy"]?.match(/'nonce-([^']+)'/)?.[1];
  expect(nonce).toBeTruthy();
  const init = page.locator("head #enterprise-theme-init");
  expect(await init.evaluate(el => (el as HTMLScriptElement).nonce)).toBe(nonce);
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
});

test("theme follows OS, syncs open tabs and remembers explicit modes", async ({page, context}) => {
  await page.emulateMedia({colorScheme:"dark", reducedMotion:"reduce"});
  const other = await context.newPage();
  await Promise.all([page.goto("/workspace"), other.goto("/workspace")]);
  const root = page.locator("html");
  const toggle = page.getByRole("button", {name:/Сменить тему/});
  await expect(other.getByLabel("Email")).toBeVisible();
  await toggle.click();
  await expect(other.locator("html")).toHaveAttribute("data-theme", "light");
  await toggle.click();
  await expect(root).toHaveAttribute("data-theme-mode", "system");
  await expect(root).toHaveAttribute("data-theme", "dark");
  await page.emulateMedia({colorScheme:"light", reducedMotion:"reduce"});
  await expect(root).toHaveAttribute("data-theme", "light");
  await page.reload();
  await expect(root).toHaveAttribute("data-theme-mode", "system");
  await expect(toggle).toHaveCSS("transition-duration", /^0(?:s|ms)(, 0s)*$/);
  await toggle.click();
  await expect(other.locator("html")).toHaveAttribute("data-theme", "dark");
  await other.close();
});

test("login remains keyboard accessible when storage is unavailable", async ({page}) => {
  await page.addInitScript(() => Object.defineProperty(window, "localStorage", {
    get() { throw new DOMException("Storage disabled", "SecurityError"); },
  }));
  await page.goto("/workspace");
  const toggle = page.getByRole("button", {name:/Сменить тему/});
  await expect(toggle).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(toggle).toBeFocused();
  await expect(toggle).toHaveCSS("outline-style", "solid");
  await page.keyboard.press("Enter");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Email")).toBeFocused();
});

test("login fits the foundation width matrix in both palettes", async ({page}) => {
  await page.goto("/workspace");
  await expect(page.getByLabel("Email")).toBeVisible();
  for (const theme of ["dark", "light"]) {
    if (theme === "light") await page.getByRole("button", {name:/Сменить тему/}).click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
    await expect(page.locator(".login .brand-mark")).toHaveCSS("background-image", /register\.svg/);
    for (const width of [320,360,390,430,768,1024,1280,1366,1440,1920]) {
      await page.setViewportSize({width, height:844});
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    }
  }
});

test("Register uses the same local SVG on the login screen and browser tab", async ({page}) => {
  await page.goto("/workspace");
  const icon = page.locator('link[rel="icon"][type="image/svg+xml"]');
  await expect(icon).toHaveAttribute("href", "/register.svg");
  const mark = page.locator(".login .brand-mark");
  await expect(mark).toBeVisible();
  await expect(mark).toHaveAttribute("aria-hidden", "true");
  const src = new URL("/register.svg", page.url()).href;
  await expect(mark).toHaveCSS("background-image", `url("${src}")`);
  const response = await page.request.get(src);
  expect(response.ok()).toBe(true);
  expect(response.headers()["content-type"]).toMatch(/^image\/svg\+xml/);
  const coverage = await page.evaluate(async url => {
    const image = new Image();
    image.src = url;
    await image.decode();
    const canvas = document.createElement("canvas");
    const ctx = canvas.getContext("2d")!;
    return [16, 24, 32, 36, 48].map(size => {
      canvas.width = canvas.height = size;
      ctx.drawImage(image, 0, 0, size, size);
      const pixels = ctx.getImageData(0, 0, size, size).data;
      let alpha = 0;
      for (let i = 3; i < pixels.length; i += 4) alpha += pixels[i];
      return alpha / (255 * size * size);
    });
  }, src);
  for (const ratio of coverage) {
    expect(ratio).toBeGreaterThan(0.25);
    expect(ratio).toBeLessThan(0.55);
  }
});
