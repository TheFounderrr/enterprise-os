import {
  CalendarDays, CalendarOff, CircleCheckBig, CircleUserRound, ClipboardList,
  FolderKanban, LayoutDashboard, Network, Users, type LucideIcon,
} from "lucide-react";
import type { User } from "../data";

export const workspacePath = "/workspace";

const sections = {
  home: { href: workspacePath, icon: LayoutDashboard, group: "Работа" },
  projects: { href: "/projects", icon: FolderKanban, group: "Работа", detail: "Проект" },
  tasks: { href: "/tasks", icon: CircleCheckBig, group: "Работа", detail: "Задача" },
  employees: { href: "/employees", icon: Users, group: "Компания", detail: "Сотрудник" },
  structure: { href: "/structure", icon: Network, group: "Компания" },
  schedule: { href: "/schedule", icon: CalendarDays, group: "Время" },
  requests: { href: "/requests", icon: ClipboardList, group: "Время", detail: "Заявление" },
  absences: { href: "/absences", icon: CalendarOff, group: "Время" },
  profile: { href: "/profile", icon: CircleUserRound, group: "Личное" },
} as const;

export type Destination = {
  href: string; icon: LucideIcon; label: string; group: string; detail?: string;
};

type Names = Partial<Record<keyof typeof sections, string>>;
const common = { structure: "Оргструктура", profile: "Мой профиль" };
const company = {
  ...common, projects: "Проекты", tasks: "Задачи", employees: "Сотрудники",
  requests: "Заявления", schedule: "График смен",
};

// Display destinations only. Every request still requires server authorization.
const names: Record<User["role"], Names> = {
  DIRECTOR: { ...company, home: "Обзор" },
  HR: { ...company, home: "Панель HR", absences: "Отпуска и отсутствия" },
  MANAGER: {
    ...company, home: "Обзор команды", employees: "Моя команда",
    schedule: "График команды", requests: "Мои заявления",
  },
  EMPLOYEE: {
    ...common, home: "Мой обзор", tasks: "Мои задачи", projects: "Доступные проекты",
    schedule: "Мой график", requests: "Мои заявления",
  },
};

export function destinations(role: User["role"]): Destination[] {
  return (Object.keys(sections) as (keyof typeof sections)[]).flatMap(key => {
    const label = names[role]?.[key];
    return label ? [{ ...sections[key], label }] : [];
  });
}

export function sidebarDestinations(items: Destination[], role: User["role"]) {
  return items.filter(item => item.href !== "/profile" || role === "EMPLOYEE");
}

export function creationActions(role: User["role"], hostedDemo: boolean, create: (kind: string) => void) {
  const action = (kind: string, label: string) => ({ label, onSelect: () => create(kind) });
  const actions = [];
  if (role === "DIRECTOR" || role === "MANAGER") actions.push(action("task", "Новая задача"));
  if (role === "DIRECTOR") actions.push(action("project", "Новый проект"));
  if (role === "DIRECTOR" || role === "HR") {
    actions.push(action("employee", "Добавить сотрудника"), action("department", "Создать отдел"));
  }
  actions.push(action("LEAVE", "Заявление на отпуск"));
  if (!hostedDemo) actions.push(action("SICK", "Оформить больничный"));
  return actions;
}
