import { expect, test, type Page } from "@playwright/test";

import { dateKey, dateText, offset, type Overview, type User } from "../components/data";

const password = process.env.DEMO_PASSWORD;
test.skip(!password, "Set DEMO_PASSWORD and start the seeded workspace");

async function signIn(page: Page, role: string) {
  await page.goto("/workspace");
  await page.getByLabel("Email").fill(role + "@demo.example");
  await page.getByLabel("Пароль", {exact:true}).fill(password!);
  await page.getByRole("button",{name:"Войти",exact:true}).click();
  await expect(page.getByRole("heading",{name:/Добро пожаловать/})).toBeVisible();
}

for (const [role,title,widget,menuItem] of [["director","Панель директора","Выполнение по отделам","Оргструктура"],["hr","Панель HR","Очередь согласования","Отпуска и отсутствия"],["manager","Панель руководителя","Нагрузка команды","График команды"],["employee","Личный кабинет","Мои задачи на сегодня","Мой график"]]) {
  test(role + " opens the role dashboard", async ({page}) => {
    const overview = page.waitForResponse(r => new URL(r.url()).pathname === "/api/overview" && r.ok());
    const account = page.waitForResponse(r => new URL(r.url()).pathname === "/api/me" && r.ok());
    await signIn(page,role);
    const data: Overview = await (await overview).json();
    const me: User = await (await account).json();
    expect(me.role).toBe(role.toUpperCase());
    const c = data.counts;
    const plan = c.planned ? c.completion + "%" : "—";
    const metrics = {
      director: [c.employees,c.projects,plan,c.overdue],
      hr: [c.employees,c.pending,c.leave,c.absent],
      manager: [c.employees,c.active,c.overdue,plan],
      employee: [c.active,c.completed,me.leave_days === null ? "Не установлен" : me.leave_days+" дн.",
        data.next_shift ? dateText(data.next_shift.day) : "—"],
    }[role];
    expect(metrics).toBeDefined();
    await expect(page.locator("main .metric-link strong")).toHaveText(metrics!.map(String));
    expect(data.trend.reduce((total,row)=>total+row.done,0)).toBe(c.finished);
    expect(data.trend.reduce((total,row)=>total+row.planned,0)).toBe(c.planned);
    expect(Object.values(data.project_status).reduce((sum,n)=>sum+n,0)).toBe(data.projects.length);
    if (role === "employee" || role === "manager") {
      expect(data.activity).toBeUndefined();
      expect(data.department_stats).toBeUndefined();
    }
    if (role !== "director") await expect(page.locator("main").getByRole("button",{name:"Создать проект"})).toHaveCount(0);
    await expect(page.locator("main").getByText(title,{exact:true})).toBeVisible();
    await page.getByRole("button",{name:"Сменить тему"}).click();
    await expect(page.locator("html")).toHaveAttribute("data-theme","light");
    await page.reload();
    await expect(page.locator("main").getByText(title,{exact:true})).toBeVisible();
    await expect(page.locator("html")).toHaveAttribute("data-theme","light");
    await expect(page.getByRole("heading",{name:widget,exact:true})).toBeVisible();
    const nav = page.getByRole("navigation",{name:"Разделы"});
    if (!(await nav.isVisible())) await page.getByRole("button",{name:"Меню",exact:true}).click();
    await expect(nav.getByRole("link",{name:menuItem,exact:true})).toBeVisible();
    if (role==="employee") await expect(nav.getByRole("link",{name:"Сотрудники",exact:true})).toHaveCount(0);
    if (role==="hr") await expect(page.getByRole("heading",{name:"Статусы проектов",exact:true})).toHaveCount(0);
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  });
}

test("dashboard filtering, drill-down and responsive widths", async ({page},info) => {
  test.skip(info.project.name === "mobile", "Desktop viewport is resized to all required sizes");
  await signIn(page,"director");
  const department = page.getByRole("combobox",{name:"Отдел",exact:true});
  await expect.poll(() => department.locator("option").count()).toBeGreaterThan(1);
  const value = await department.locator("option").nth(1).getAttribute("value");
  await department.selectOption(value!);
  const section = page.locator("main");
  const drill = section.getByRole("link",{name:/Выполнение плана/});
  await expect(drill).toHaveAttribute("href",new RegExp("department="+value));
  for (const [width,height] of [[1920,1080],[1440,900],[1366,768],[768,1024],[390,844]]) {
    await page.setViewportSize({width,height});
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  }
  await drill.click();
  await expect(page.getByRole("combobox",{name:"Отдел",exact:true})).toHaveValue(value!);
  await expect(page.getByRole("button",{name:"Сбросить период"})).toBeVisible();
});

test("director expands departments and opens a server-filtered directory profile", async ({page}, info) => {
  await signIn(page,"director");
  await page.goto("/structure");
  const name = "Оргструктура " + info.project.name;
  const create = page.getByText("Создать отдел",{exact:true});
  await create.click();
  const rootForm = create.locator("..");
  await rootForm.getByLabel("Название отдела").fill(name);
  await rootForm.getByRole("button",{name:"Сохранить отдел"}).click();
  const expand = page.getByRole("button",{name:"Дочерние отделы: " + name});
  await expect(expand).toBeVisible();
  const branch = expand.locator("..");
  const addChild = branch.getByText("Добавить дочерний отдел",{exact:true});
  await addChild.click();
  const childForm = addChild.locator("..");
  await childForm.getByLabel("Название отдела").fill(name + " дочерний");
  const created = page.waitForResponse(response => response.url().endsWith("/api/organization/departments") &&
    response.request().method() === "POST");
  await childForm.getByRole("button",{name:"Сохранить отдел"}).click();
  expect((await created).status()).toBe(201);
  await expand.click();
  await expect(page.getByText(name + " дочерний",{exact:true})).toBeVisible();
  await page.goto("/employees");
  await page.getByPlaceholder("Имя или должность").fill("Арман");
  await page.getByRole("button",{name:"Найти",exact:true}).click();
  await page.getByRole("link",{name:/Арман/}).click();
  await expect(page.getByRole("heading",{name:"Рабочий профиль"})).toBeVisible();
});

test("employee submits leave and HR approves it", async ({page, browser}, info) => {
  await signIn(page,"employee");
  await page.getByRole("button",{name:"Подать заявление на отпуск"}).click();
  const start = info.project.name === "desktop" ? 40 : 150;
  const tracked = await page.request.get("/api/requests");
  const intervals: {start:string; end:string; status:string}[] = await tracked.json();
  const days = Array.from({length:90},(_,i) => offset(dateKey(),start + i));
  const day = days.find(date => !intervals.some(r => ["PENDING","APPROVED"].includes(r.status) && r.start <= date && date <= r.end));
  expect(day).toBeDefined();
  await page.getByLabel("Тип отпуска").selectOption("UNPAID");
  await page.getByLabel("Дата начала").fill(day!);
  await page.getByLabel("Дата окончания").fill(day!);
  await page.getByLabel("Комментарий").fill("Демонстрационная заявка Playwright");
  await page.getByRole("button",{name:"Продолжить",exact:true}).click();
  const submitted = page.waitForResponse(response => response.url().endsWith("/api/requests") && response.request().method() === "POST");
  await page.getByRole("button",{name:"Отправить заявление",exact:true}).click();
  const response = await submitted;
  expect(response.status()).toBe(201);
  const {id} = await response.json();
  const hr = await browser.newPage({baseURL:info.project.use.baseURL});
  await signIn(hr,"hr");
  await hr.goto("/requests/" + id);
  await hr.getByRole("button",{name:"Сохранить решение"}).click();
  await expect(hr.getByText("Одобрено",{exact:true}).first()).toBeVisible();
  await hr.close();
  await page.goto("/requests/" + id);
  await expect(page.getByText("Одобрено",{exact:true}).first()).toBeVisible();
});

test("annual leave spans two entitlements and keeps review history private", async ({page, browser}, info) => {
  await signIn(page,info.project.name === "desktop" ? "director" : "manager");
  const balance = await (await page.request.get("/api/leave/balance")).json();
  const applicant = await (await page.request.get("/api/me")).json();
  const start = balance.year + "-12-31", end = (balance.year + 1) + "-01-01";
  const nextBefore = await (await page.request.get("/api/leave/balance?year=" + (balance.year + 1))).json();
  await page.goto("/requests");
  await page.getByLabel("Год",{exact:true}).fill(String(balance.year + 1));
  await page.getByRole("button",{name:"Показать остаток"}).click();
  await expect(page.getByText((balance.year + 1) + " · Остаток: " + nextBefore.remaining + " дн.")).toBeVisible();

  await page.getByRole("button",{name:"Подать отпуск"}).click();
  await page.getByLabel("Дата начала").fill(start);
  await page.getByLabel("Дата окончания").fill(end);
  await page.getByRole("button",{name:"Продолжить",exact:true}).click();
  await expect(page.getByText(new RegExp(balance.year + " · 1 дн."))).toBeVisible();
  await expect(page.getByText(new RegExp((balance.year + 1) + " · 1 дн."))).toBeVisible();
  const submitted = page.waitForResponse(r => r.url().endsWith("/api/requests") && r.request().method() === "POST");
  await page.getByRole("button",{name:"Отправить заявление",exact:true}).click();
  const submission = await submitted;
  expect(submission.status()).toBe(201);
  const {id} = await submission.json();
  const hr = await browser.newPage({baseURL:info.project.use.baseURL});
  try {
    await signIn(hr,"hr");
    await hr.goto("/employees/" + applicant.id);
    await hr.getByLabel("Год действия").fill(String(balance.year + 2));
    await hr.getByLabel("Календарные дни").fill("10");
    await hr.getByLabel("Основание").fill("Согласованный лимит пилота");
    await hr.getByRole("button",{name:"Установить лимит",exact:true}).click();
    await expect(hr.getByText((balance.year + 2) + " · установлен лимит 10 дн.")).toBeVisible();
    await hr.goto("/requests");
    const queue = hr.getByRole("heading",{name:"Очередь согласования отпусков"}).locator("..").locator("..");
    await queue.locator('a[href="/requests/' + id + '"]').click();
    await hr.getByRole("combobox",{name:/Решение/}).selectOption("RETURNED");
    const privateReason = "Уточните даты отпуска";
    await hr.getByLabel("Причина решения").fill(privateReason);
    await hr.getByRole("button",{name:"Сохранить решение"}).click();
    await expect(hr.getByText("На исправлении",{exact:true}).first()).toBeVisible();
    await page.goto("/requests/" + id);
    await expect(page.getByText(privateReason)).toBeVisible();
    await page.getByRole("button",{name:"Исправить заявление"}).click();
    await page.getByRole("button",{name:"Продолжить",exact:true}).click();
    await page.getByRole("button",{name:"Отправить заявление",exact:true}).click();
    await expect(page.getByText("На согласовании",{exact:true}).first()).toBeVisible();
    await hr.reload();
    await hr.getByRole("button",{name:"Сохранить решение"}).click();
    await expect(hr.getByText("Одобрено",{exact:true}).first()).toBeVisible();
    await page.reload();
    await expect(page.getByText("Одобрено",{exact:true}).first()).toBeVisible();
    await page.getByRole("button",{name:/^Уведомления/}).click();
    await expect(page.getByRole("button",{name:/Заявление одобрено/})).toBeVisible();
    const schedule = await (await page.request.get("/api/schedule?start=" + start + "&end=" + end)).json();
    expect(schedule.absences).toContainEqual(expect.objectContaining({id,start,end}));
    expect(JSON.stringify(schedule)).not.toContain(privateReason);
    for (const [year, before] of [[balance.year,balance],[balance.year + 1,nextBefore]]) {
      const after = await (await page.request.get("/api/leave/balance?year=" + year)).json();
      expect(after.remaining).toBe(before.remaining - 1);
    }
    await page.goto("/requests");
    await page.getByRole("button",{name:"Подать отпуск"}).click();
    const rejectionDay = (balance.year + 1) + "-01-03";
    await page.getByLabel("Дата начала").fill(rejectionDay);
    await page.getByLabel("Дата окончания").fill(rejectionDay);
    await page.getByRole("button",{name:"Продолжить",exact:true}).click();
    const rejectedSubmission = page.waitForResponse(r => r.url().endsWith("/api/requests") && r.request().method() === "POST");
    await page.getByRole("button",{name:"Отправить заявление",exact:true}).click();
    const rejectedResponse = await rejectedSubmission;
    expect(rejectedResponse.status()).toBe(201);
    const {id:rejectedId} = await rejectedResponse.json();
    await hr.goto("/requests/" + rejectedId);
    await hr.getByRole("combobox",{name:/Решение/}).selectOption("REJECTED");
    await hr.getByLabel("Причина решения").fill("Согласуйте другой период");
    await hr.getByRole("button",{name:"Сохранить решение"}).click();
    await expect(hr.getByText("Отклонено",{exact:true}).first()).toBeVisible();
    await page.goto("/requests/" + rejectedId);
    await expect(page.getByText("Отклонено",{exact:true}).first()).toBeVisible();
    const afterRejection = await (await page.request.get("/api/leave/balance?year=" + (balance.year + 1))).json();
    expect(afterRejection.remaining).toBe(nextBefore.remaining - 1);
  } finally {
    await hr.close();
  }
});

function syntheticPdf() {
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 72 72] >>",
  ];
  let source = "%PDF-1.7\n";
  const offsets = objects.map((object, index) => {
    const start = source.length;
    source += `${index + 1} 0 obj\n${object}\nendobj\n`;
    return String(start).padStart(10, "0");
  });
  const xref = source.length;
  source += "xref\n0 4\n0000000000 65535 f \n";
  source += offsets.map((offset) => `${offset} 00000 n \n`).join("");
  source += `trailer\n<< /Size 4 /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return Buffer.from(source);
}

test("employee uploads a PDF which only the owner and HR can download", async ({page,browser}, info) => {
  await signIn(page,"employee");
  await page.getByRole("button",{name:"Загрузить больничный"}).click();
  const tracked = await page.request.get("/api/requests");
  const intervals: {start:string; end:string; status:string}[] = await tracked.json();
  const start = info.project.name === "desktop" ? 245 : 300;
  const days = Array.from({length:45},(_,i) => offset(dateKey(),start + i));
  const day = days.find(date => !intervals.some(r => ["PENDING","APPROVED"].includes(r.status) && r.start <= date && date <= r.end));
  expect(day).toBeDefined();
  await page.getByLabel("Дата начала").fill(day!);
  await page.getByLabel("Дата окончания").fill(day!);
  await page.getByLabel(/Медицинский документ/).setInputFiles({
    name:"qa-document.pdf",mimeType:"application/pdf",buffer:syntheticPdf(),
  });
  await page.getByRole("button",{name:"Продолжить",exact:true}).click();
  const submitted = page.waitForResponse(response => response.url().endsWith("/api/requests") && response.request().method() === "POST");
  await page.getByRole("button",{name:"Отправить заявление",exact:true}).click();
  const result = await submitted;
  expect(result.status()).toBe(201);
  const {id} = await result.json();
  const path = "/api/requests/" + id + "/document";
  expect((await page.request.get(path)).status()).toBe(200);
  for (const [role,status] of [["manager",404],["director",404],["hr",200]] as const) {
    const viewer = await browser.newPage({baseURL:info.project.use.baseURL});
    await signIn(viewer,role);
    expect((await viewer.request.get(path)).status()).toBe(status);
    await viewer.close();
  }
});
