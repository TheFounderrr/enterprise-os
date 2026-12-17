import { test, expect, type Page } from "@playwright/test";
import { pathToFileURL } from "node:url";
import { resolve } from "node:path";
import type { AxeResults } from "axe-core";

const file = pathToFileURL(resolve(".local/foundation.html")).href;
const errors = new Set<string>();

test.beforeEach(async ({ page }) => {
  errors.clear();
  page.on("pageerror", error => errors.add(error.message.slice(0, 100)));
  page.on("request", request => {
    if (/^https?:/.test(request.url())) errors.add("External request");
  });
  await page.goto(file);
  await expect(page.getByRole("heading", { name: "Команда", exact: true })).toBeVisible();
});

test.afterEach(() => expect([...errors]).toEqual([]));

test("modal owns focus, validates the date range and restores its trigger", async ({ page }) => {
  const open = page.getByRole("button", { name: "Заявление", exact: true });
  await open.focus();
  await page.keyboard.press("Enter");
  const dialog = page.getByRole("dialog", { name: "Заявление на отпуск" });
  await expect(dialog.getByRole("button", { name: "Закрыть" })).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(dialog.getByRole("radio", { name: "Ежегодный" })).toBeFocused();
  await page.keyboard.press("ArrowRight");
  await expect(dialog.getByRole("radio", { name: "Без оплаты" })).toBeChecked();
  await dialog.getByLabel("Начало").fill("2027-02-24");
  await expect(dialog.getByLabel("Окончание")).toHaveAccessibleDescription("Окончание раньше начала");
  const end = dialog.getByLabel("Окончание");
  await expect.poll(() => end.evaluate((node: HTMLInputElement) => node.validity.valid)).toBe(false);
  await end.fill("2027-02-24");
  await expect.poll(() => end.evaluate((node: HTMLInputElement) => node.validity.valid)).toBe(true);
  await end.fill("2027-02-26");
  await expect(dialog.getByRole("alert")).toHaveCount(0);
  await dialog.getByLabel("Проверил даты").check();
  await dialog.getByRole("button", { name: "Проверить черновик" }).click();
  await expect(open).toBeFocused();
  await expect(page.getByText(/Черновик проверен/)).toBeVisible();
  await page.getByRole("button", { name: "Закрыть уведомление" }).click();
  await expect(open).toBeFocused();
  await open.click();
  await page.keyboard.press("Escape");
  await expect(open).toBeFocused();
});

test("tabs, confirmation, switch and tooltip are keyboard accessible", async ({ page }) => {
  await page.getByRole("tab", { name: "Справочник" }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("tab", { name: "Уведомления" })).toHaveAttribute("aria-selected", "true");
  const action = page.getByRole("button", { name: "Отметить прочитанным" });
  const toggle = page.getByRole("switch").first();
  await toggle.focus();
  await page.keyboard.press("Space");
  await expect(toggle).not.toBeChecked();
  await expect(page.getByRole("switch").last()).toBeDisabled();
  await action.click();
  await expect(page.getByRole("alertdialog").getByRole("button", { name: "Отмена" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(action).toBeFocused();
  await action.click();
  const confirm = page.getByRole("button", { name: "Подтвердить" });
  await expect(confirm).toHaveAttribute("data-variant", "primary");
  await confirm.click();
  await expect(action).toBeDisabled();
  await expect(toggle).toBeFocused();
  await page.getByRole("tab", { name: "Уведомления" }).press("End");
  const help = page.getByRole("button", { name: "О датах" });
  await help.focus();
  await expect(page.getByRole("tooltip")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("tooltip")).toBeHidden();
  await expect(help).toBeFocused();
});

test("menu supports arrows, Escape, empty, busy, error and retry", async ({page}) => {
  const menu = page.getByRole("button", { name: "Вид таблицы" });
  await menu.press("ArrowUp");
  await expect(page.getByRole("menuitem", { name: "Ошибка" })).toBeFocused();
  await page.keyboard.press("Home");
  await page.keyboard.press("ArrowDown");
  await expect(page.getByRole("menuitem", { name: "Пустая таблица" })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(menu).toBeFocused();
  for (const name of ["Пустая таблица", "Загрузка", "Ошибка"]) {
    await menu.click();
    await page.getByRole("menuitem", { name }).click();
    await expect(menu).toBeFocused();
    const table = page.getByRole("table");
    await expect(table.getByRole("checkbox")).toHaveCount(0);
    if (name === "Загрузка") await expect(table).toHaveAttribute("aria-busy", "true");
    if (name === "Пустая таблица") await expect(table).toContainText("Сотрудники не найдены");
  }
  await page.getByRole("button", { name: "Повторить" }).click();
  await expect(page.getByRole("table").getByRole("checkbox")).toHaveCount(4);
  const region = page.getByRole("region", { name: "Сотрудники" });
  await expect(region).toBeFocused();
  await menu.press("Enter");
  await expect(page.getByRole("menuitem").first()).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("menu")).toBeHidden();
  await expect(region).toBeFocused();
});

test("popover dismisses on Escape and outside click", async ({ page }) => {
  const button = page.getByRole("button", { name: "Сводка" });
  await button.click();
  const popup = page.getByRole("dialog", { name: "Сводка" });
  await expect(popup).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(popup.getByRole("switch")).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(button).toBeFocused();
  await button.click();
  await expect(popup).toBeVisible();
  await page.getByRole("heading", { name: "Команда", exact: true }).click();
  await expect(popup).toBeHidden();
});

test("controlled sort, selection, pages, filters and row drawer", async ({ page }) => {
  const table = page.getByRole("table");
  const days = table.getByRole("columnheader", { name: "Дней отпуска" });
  await days.getByRole("button").click();
  await expect(days).toHaveAttribute("aria-sort", "ascending");
  await expect(table.getByRole("row").nth(1)).toContainText("Әлия");
  await days.getByRole("button").click();
  await expect(days).toHaveAttribute("aria-sort", "descending");
  const select = table.getByRole("checkbox").first();
  await select.check();
  await expect(page.getByText("Выбрано 1")).toBeVisible();
  await page.getByRole("button", { name: "Далее" }).click();
  await expect(table.getByRole("checkbox")).toHaveCount(2);
  await page.getByRole("button", { name: "Первая страница" }).click();
  await expect(select).not.toBeChecked();
  await page.getByLabel("Отдел", { exact: true }).selectOption("Продукт");
  await page.getByRole("searchbox").fill("Әлия");
  await expect(table.getByRole("checkbox")).toHaveCount(1);
  const profile = table.getByRole("button", { name: /Профиль/ });
  await profile.click();
  await expect(page.getByRole("dialog")).toContainText("Әлия");
  await page.keyboard.press("Escape");
  await expect(profile).toBeFocused();
});

async function audit(page: Page) {
  const violations = await page.evaluate(async () => {
    const { axe } = window as unknown as { axe: {run: (options: object) => Promise<AxeResults>} };
    const result = await axe.run({ runOnly: { type: "tag", values: ["wcag2a","wcag2aa","wcag21a","wcag21aa","wcag22aa"] } });
    return result.violations.map(rule => [rule.id, rule.nodes.slice(0, 3).map(node => node.target)]);
  });
  expect.soft(violations).toEqual([]);
}

test("both palettes, responsive widths, axe and system preference", async ({ page }) => {
  test.setTimeout(90000);
  await page.addScriptTag({ path: require.resolve("axe-core/axe.min.js") });
  await page.evaluate(() => document.fonts.ready);
  const change = page.getByRole("button", { name: /Сменить тему/ });
  for (const mode of ["dark", "light"]) {
    await expect(page.locator("html")).toHaveAttribute("data-theme", mode);
    for (const width of [320,360,390,430,768,1024,1280,1366,1440,1920]) {
      await page.setViewportSize({ width, height: 900 });
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      if (width === 320 || width === 1440) await audit(page);
    }
    await page.setViewportSize({ width: 390, height: 844 });
    await page.getByRole("button", { name: "Заявление", exact: true }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await audit(page);
    await page.keyboard.press("Escape");
    await page.getByRole("button", {name: /Профиль/}).first().click();
    await expect(page.getByRole("dialog", {name:"Профиль сотрудника"})).toBeVisible();
    await audit(page);
    await page.keyboard.press("Escape");
    await page.getByRole("button", { name: "Сводка" }).click();
    await expect(page.getByRole("dialog", { name: "Сводка" })).toBeFocused();
    await audit(page);
    await page.keyboard.press("Escape");
    await page.getByRole("button", {name:"Вид таблицы"}).click();
    await expect(page.getByRole("menuitem").first()).toBeFocused();
    await audit(page);
    await page.keyboard.press("Escape");
    await page.getByRole("tab", { name: "Уведомления" }).click();
    await page.getByRole("button", { name: "Отметить прочитанным" }).click();
    await audit(page);
    await page.keyboard.press("Escape");
    await page.getByRole("tab", { name: "Поля" }).click();
    await audit(page);
    await page.getByRole("tab", { name: "Справочник" }).click();
    await change.click();
  }
  await page.emulateMedia({ colorScheme: "light" });
  await expect(page.locator("html")).toHaveAttribute("data-theme-mode", "system");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await page.emulateMedia({ colorScheme: "dark" });
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
});

test("date controls enforce local calendar constraints without timezone conversion", async ({ page }) => {
  await page.getByRole("tab", { name: "Поля" }).click();
  const input = page.getByLabel("Дата начала", { exact: true });
  const valid = () => input.evaluate((date: HTMLInputElement) => date.checkValidity());
  expect(await valid()).toBe(false);
  for (const date of ["2026-12-31", "2028-01-01"]) {
    await input.fill(date);
    expect(await valid()).toBe(false);
  }
  for (const date of ["2027-01-01", "2027-12-31"]) {
    await input.fill(date);
    expect(await valid()).toBe(true);
    await expect(input).toHaveValue(date);
  }
});

test("compact records retain fields, keyboard sorting, actions and selection", async ({ page }) => {
  const table = page.getByRole("table");
  const record = table.getByRole("row").nth(1);
  for (const width of [320, 360, 390, 430, 640]) {
    await page.setViewportSize({ width, height: 844 });
    await expect(record.getByRole("cell")).toHaveCount(6);
    for (const text of ["Айша Қанат", "Руководитель отдела", "Разработка", "Работает", "24"]) {
      await expect(record.getByText(text, { exact: true })).toBeVisible();
    }
    const region = page.getByRole("region", {name: "Сотрудники"});
    expect(await region.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  }
  await table.getByRole("button", {name: "Дней отпуска"}).press("Enter");
  await expect(record).toContainText("Әлия");
  const check = record.getByRole("checkbox");
  await check.press("Space");
  await expect(check).toBeChecked();
  const profile = record.getByRole("button", {name: /Профиль/});
  await profile.press("Enter");
  const drawer = page.getByRole("dialog");
  await expect(drawer.getByRole("button", {name:"Закрыть"})).toBeFocused();
  await expect(drawer).toHaveCSS("animation-name", "none");
  await page.keyboard.press("Escape");
  await expect(profile).toBeFocused();
});

test("menus and help work without native popovers", async ({page}) => {
  await page.addInitScript(() => {
    Object.defineProperty(HTMLElement.prototype, "showPopover", { value: undefined });
  });
  await page.reload();
  const menu = page.getByRole("button", {name: "Вид таблицы"});
  await menu.press("ArrowDown");
  await expect(page.getByRole("menuitem").first()).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(menu).toBeFocused();
  const summary = page.getByRole("button", { name: "Сводка" });
  await summary.click();
  await expect(page.getByRole("dialog", {name:"Сводка"})).toBeFocused();
  await page.getByRole("heading", {name: "Команда", exact: true}).click();
  await expect(page.getByRole("dialog")).toBeHidden();
  await page.getByRole("tab", {name: "Поля"}).click();
  await page.getByRole("button", {name:"О датах"}).focus();
  await expect(page.getByRole("tooltip")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("tooltip")).toBeHidden();
});
