import { expect, test, type Locator } from "@playwright/test";
import { creationActions } from "../components/shell/navigation";

async function checkTouchTargets(controls: Locator) {
  const undersized = await controls.evaluateAll(nodes => nodes.filter(node => {
    const rect = node.getBoundingClientRect();
    return rect.width < 44 || rect.height < 44;
  }).length);
  expect(undersized).toBe(0);
}

const password = process.env.DEMO_PASSWORD;
test.skip(!password, "Set DEMO_PASSWORD and start the seeded workspace");

const work = ["Обзор", "Проекты", "Задачи", "Сотрудники", "Оргструктура", "График смен", "Заявления"];
const roles = {
  director: work,
  hr: ["Панель HR", ...work.slice(1), "Отпуска и отсутствия"],
  manager: ["Обзор команды", "Проекты", "Задачи", "Моя команда", "Оргструктура", "График команды", "Мои заявления"],
  employee: ["Мой обзор", "Доступные проекты", "Мои задачи", "Оргструктура", "Мой график", "Мои заявления", "Мой профиль"],
};

const roleKeys = { director: "DIRECTOR", hr: "HR", manager: "MANAGER", employee: "EMPLOYEE" } as const;

for (const role of Object.keys(roles) as (keyof typeof roles)[]) {
  const links = roles[role];
  test(role + " can navigate only the role's destinations from the shell", async ({ page, isMobile }) => {
    await page.goto("/");
    await page.getByRole("banner").getByRole("link", { name: "Sign in", exact: true }).click();
    await page.getByLabel("Email").fill(role + "@demo.example");
    await page.getByLabel("Пароль", { exact: true }).fill(password!);
    await page.getByRole("button", { name: "Войти", exact: true }).click();
    if (role === "director") {
      await expect(page.getByRole("heading", { name: /Добро пожаловать/ })).toBeVisible();
      await page.goto("/");
      await page.locator("#about").getByRole("link", { name: "Get Started" }).click();
      await expect(page).toHaveURL(/\/workspace$/);
      await expect(page.getByRole("heading", { name: /Добро пожаловать/ })).toBeVisible();
    }
    const button = (name: string) => page.getByRole("button", { name, exact: true });
    const nav = page.getByRole("navigation", { name: "Разделы", exact: true });
    if (isMobile) {
      await expect(button("Меню")).toBeVisible();
      await checkTouchTargets(page.getByRole("banner").getByRole("button"));
      await button("Меню").tap();
    }
    await expect(nav.getByRole("link")).toHaveCount(links.length);
    for (const name of links) {
      const link = role === "hr" && name === "Заявления"
        ? nav.getByRole("link", { name: /^Заявления( \d+ в ожидании)?$/ })
        : nav.getByRole("link", { name, exact: true });
      await expect(link).toBeVisible();
    }
    await expect(nav.getByRole("link").first()).toHaveAttribute("aria-current", "page");
    // Exercise the server guard independently of the navigation configuration.
    const audit = await page.request.get("/api/security/audit?limit=1");
    expect(audit.status()).toBe(role === "director" ? 200 : 403);
    if (isMobile) {
      // During the drawer's translation, subpixel rounding can report 43.99998 for a 44px control.
      await page.getByRole("dialog").evaluate(async drawer => {
        await Promise.all(drawer.getAnimations().map(animation => animation.finished));
      });
      await checkTouchTargets(nav.getByRole("link"));
      await checkTouchTargets(page.getByRole("dialog").getByRole("button"));
      await page.keyboard.press("Escape");
      await expect(button("Меню")).toBeFocused();
    } else {
      await button("Свернуть панель").click();
      await page.reload();
      await expect(button("Развернуть панель")).toBeVisible();
      await nav.getByRole("link").first().focus();
      await expect(page.getByRole("tooltip")).toHaveText(links[0]);
      await page.keyboard.press("Escape");
      await expect(page.getByRole("tooltip")).toHaveCount(0);
      await button("Развернуть панель").click();
      for (const width of [320, 360, 390, 430, 768, 900, 901, 1024, 1280, 1366, 1440, 1920]) {
        await page.setViewportSize({ width, height: 900 });
        await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      }
    }

    const trigger = page.getByRole("button", { name: /^Поиск разделов/ });
    await trigger.focus();
    await page.keyboard.press("Control+k");
    const input = page.getByRole("combobox", { name: "Поиск разделов" });
    await expect(input).toBeFocused();
    const list = page.getByRole("listbox", { name: "Доступные разделы" });
    const destinations = [...new Set([...links, "Мой профиль"])];
    await expect(list.getByRole("option")).toHaveCount(destinations.length);
    for (const name of destinations) await expect(list.getByRole("option").filter({ hasText: name })).toBeVisible();
    await page.keyboard.press("ArrowUp");
    await expect(list.getByRole("option", { selected: true })).toContainText("Мой профиль");
    await input.fill("неизвестный раздел");
    await expect(list.getByRole("option")).toHaveCount(0);
    await page.keyboard.press("Escape");
    await expect(trigger).toBeFocused();

    const expected = [
      ...(["director", "manager"].includes(role) ? ["Новая задача"] : []),
      ...(role === "director" ? ["Новый проект"] : []),
      ...(["director", "hr"].includes(role) ? ["Добавить сотрудника", "Создать отдел"] : []),
      "Заявление на отпуск",
    ];
    const hosted = creationActions(roleKeys[role], true, () => {});
    expect(hosted.map(item => item.label)).toEqual(expected);
    await button("Создать").click();
    const actions = page.getByRole("menuitem");
    await expect(actions).toHaveText([...expected, "Оформить больничный"]);
    await expect(actions.first()).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(button("Создать")).toBeFocused();

    if (role === "director") {
      const theme = page.getByRole("button", { name: /^Сменить тему/ });
      await theme.click();
      await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
      await theme.click();
      await expect(page.locator("html")).toHaveAttribute("data-theme-mode", "system");
      await page.emulateMedia({ colorScheme: "dark" });
      await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
      const profile = page.getByRole("button", { name: /Меню профиля/ });
      await profile.click();
      await expect(page.getByRole("dialog").getByRole("link", { name: "Мой профиль" })).toHaveAttribute("href", "/profile");
      await page.keyboard.press("Escape");
      await expect(profile).toBeFocused();
    }
    const bell = page.getByRole("button", { name: /^Уведомления/ });
    await bell.click();
    await expect(page.getByRole("dialog", { name: /^Уведомления/ })).toBeFocused();
    await page.keyboard.press("Meta+k");
    await expect(input).toBeFocused();
    await expect(bell).toHaveAttribute("aria-expanded", "false");
    await input.fill("ЗАДАЧИ");
    await expect(list.getByRole("option")).toHaveCount(1);
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/\/tasks$/);
    if (isMobile) await button("Меню").click();
    await expect(nav.locator('[aria-current="page"]')).toHaveAttribute("href", "/tasks");
    if (isMobile) await page.keyboard.press("Escape");
    await page.getByRole("button", { name: /Меню профиля/ }).click();
    await button("Выйти").click();
    await expect(button("Войти")).toBeVisible();
    expect((await page.request.get("/api/me")).status()).toBe(401);
  });
}
