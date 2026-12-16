import { test, expect } from "@playwright/test";

test("the tour works without session or business requests", async ({ page, isMobile }) => {
  const api: string[] = [];
  page.on("request", request => {
    const { pathname } = new URL(request.url());
    if (pathname.startsWith("/api/")) api.push(pathname);
  });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  const missing = await page.locator('a[href^="#"]').evaluateAll(links =>
    links.map(link => link.getAttribute("href")!.slice(1)).filter(id => !document.getElementById(id))
  );
  expect(missing).toEqual([]);
  await expect(page.locator(".lp-login")).toHaveAttribute("href", "/workspace");
  await expect(page.locator("#about .lp-primary")).toHaveAttribute("href", "/workspace");
  const header = page.getByRole("banner");
  const menu = header.getByRole("button", { name: "Open menu" });
  if (isMobile) {
    await menu.tap();
    await expect(page.getByRole("dialog")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(menu).toBeFocused();
    await menu.tap();
  }
  const navigation = page.getByRole("navigation", { name: isMobile ? "Mobile" : "Main" });
  await navigation.getByRole("link", { name: "Features" }).click();
  await expect(page).toHaveURL(/#features$/);
  await expect(page.locator("#features")).toBeInViewport();
  const examples = page.getByRole("button", { name: /^Preview / });
  await expect(examples).toHaveCount(6);
  for (const button of await examples.all()) {
    await button.click();
    await expect(page.getByRole("dialog").getByRole("listitem")).toHaveCount(3);
    await page.keyboard.press("Escape");
    await expect(button).toBeFocused();
  }
  await page.getByRole("link", { name: "Explore Platform" }).click();
  await expect(page).toHaveURL(/#product$/);
  const tab = page.getByRole("tab", { name: "Director" });
  await tab.focus();
  for (const name of ["HR", "Manager", "Employee", "Director"]) {
    await page.keyboard.press("ArrowRight");
    await expect(page.getByRole("tab", { selected: true, name })).toBeFocused();
    await expect(page.getByRole("tabpanel", { name })).toBeVisible();
  }
  const theme = header.getByRole("button", { name: /Change theme/ });
  await theme.click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await theme.click();
  await expect(page.locator("html")).toHaveAttribute("data-theme-mode", "system");
  expect(api).toEqual([]);
  await page.locator("#intro").getByRole("link", { name: "Get Started" }).first().click();
  await expect(page).toHaveURL(/\/workspace$/);
  await expect(page.getByLabel("Email")).toBeVisible();
});

for (const [fragment, title] of [["invite", "Активация учётной записи"], ["reset", "Новый пароль"]]) {
  test(fragment + " links reach the original form without sending the fragment", async ({ page }) => {
    const marker = "synthetic-fragment-only";
    let sent = false;
    page.on("request", request => {
      if (request.url().split("#")[0].includes(marker) || request.postData()?.includes(marker)) sent = true;
    });
    await page.goto("/#" + fragment + "=" + marker, { waitUntil: "commit" });
    await expect(page.getByRole("heading", { name: title })).toBeVisible();
    await expect(page).toHaveURL(/\/workspace$/);
    expect(sent).toBe(false);
  });
}
