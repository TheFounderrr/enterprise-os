import { expect, test } from "@playwright/test";

test("password visibility, keyboard order, recovery and return to landing", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/workspace");
  const email = page.getByLabel("Email", { exact: true });
  const password = page.getByLabel("Пароль", { exact: true });
  await expect(email).toHaveAttribute("autocomplete", "username");
  await expect(password).toHaveAttribute("autocomplete", "current-password");
  await expect(page.locator(".auth-stack")).toHaveCSS("animation-name", "none");
  await email.focus();
  await page.keyboard.press("Tab");
  await expect(password).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Показать пароль" })).toBeFocused();
  await page.keyboard.press("Space");
  await expect(password).toHaveAttribute("type", "text");
  await page.keyboard.press("Enter");
  await expect(password).toHaveAttribute("type", "password");
  await page.getByRole("button", { name: "Забыли пароль?" }).click();
  await expect(page.getByRole("heading", { name: "Восстановление пароля" })).toBeFocused();
  await expect(password).toHaveCount(0);
  await page.getByRole("button", { name: "Отправить ссылку" }).click();
  await expect(email).toBeFocused();
  await expect(email).toHaveAttribute("aria-invalid", "true");
  await page.getByRole("button", { name: "Назад ко входу" }).click();
  await expect(password).toHaveValue("");
  await page.getByRole("link", { name: "На главную" }).click();
  await expect(page).toHaveURL("/");
});

for (const kind of ["invite", "reset"]) {
  test(kind + " handles a rejected link without retaining the fragment", async ({ page }) => {
    const fragment = "invalid-synthetic-link".repeat(2);
    await page.goto("/workspace#" + kind + "=" + fragment);
    const field = page.getByLabel("Новый пароль", { exact: true });
    await expect(field).toHaveAttribute("autocomplete", "new-password");
    await expect(page).toHaveURL(/\/workspace$/);
    await field.fill("short");
    await field.press("Enter");
    await expect(field).toHaveAttribute("aria-invalid", "true");
    await field.fill("synthetic-test-only");
    await field.press("Enter");
    await expect(page.getByRole("main").getByRole("alert")).toContainText("срок действия");
    await expect(field).toHaveCount(0);
    expect(await page.evaluate(marker =>
      [localStorage, sessionStorage].some(store => JSON.stringify(store).includes(marker)), fragment)).toBe(false);
    await page.getByRole("button", { name: "Назад ко входу" }).click();
    await expect(page.getByLabel("Пароль", { exact: true })).toHaveValue("");
  });
}

test("unavailable service offers a working retry without reflecting server details", async ({ page }) => {
  await page.route("**/api/me", route => route.fulfill({ status: 503, json: { detail: "internal detail" } }), { times: 1 });
  await page.goto("/workspace");
  await expect(page.getByRole("main").getByRole("alert")).not.toContainText("internal detail");
  await page.getByRole("button", { name: "Повторить" }).click();
  await expect(page.getByLabel("Email")).toBeVisible();
});
