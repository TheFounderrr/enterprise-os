import {
  Activity, AlertTriangle, Bell, CalendarDays, CheckSquare, ClipboardList, Clock3, Layers3,
  Menu, Moon, PanelLeft, Plus, Search, Users, type LucideIcon,
} from "lucide-react";
import { Avatar, Badge, Panel, Stat } from "../ui";
import { destinations, sidebarDestinations } from "../shell/navigation";
import type { Role } from "../data";

type Metric = [string, string, LucideIcon, string];
const snapshots: Record<Role, { name: string; metrics: Metric[] }> = {
  DIRECTOR: { name: "Илья", metrics: [
    ["Сотрудники", "124", Users, "blue"], ["Активные проекты", "18", Layers3, "violet"],
    ["Выполнение плана", "82%", Activity, "green"], ["Просроченные", "3", AlertTriangle, "red"],
  ] },
  HR: { name: "Айгерим", metrics: [
    ["Штат", "124", Users, "blue"], ["На согласовании", "3", ClipboardList, "violet"],
    ["Сегодня в отпуске", "4", CalendarDays, "green"], ["Отсутствуют", "6", Clock3, "blue"],
  ] },
  MANAGER: { name: "Данияр", metrics: [
    ["Команда", "12", Users, "blue"], ["Активные задачи", "24", CheckSquare, "violet"],
    ["Просроченные", "2", AlertTriangle, "red"], ["Выполнение плана", "86%", Activity, "green"],
  ] },
  EMPLOYEE: { name: "Анна", metrics: [
    ["Мои задачи", "6", CheckSquare, "blue"], ["Выполнено", "12", Activity, "green"],
    ["Остаток отпуска", "18 дн.", CalendarDays, "violet"], ["Ближайшая смена", "17.12", Clock3, "blue"],
  ] },
};

function Trend() {
  return <Panel title="Динамика выполнения задач">
    <div className="lp-legend">● Выполнено　┄ План</div>
    <svg viewBox="0 0 300 99" className="lp-chart" fill="none">
      {[8, 29, 50, 71, 92].map(y => <path key={y} d={`M0 ${y}H300`} stroke="var(--border-subtle)"/>)}
      <path d="M0 91L40 79 78 53 120 36 160 29 204 23 252 17 300 11" stroke="currentColor" strokeWidth="1.4" strokeDasharray="4 4"/>
      <path d="M0 91 Q30 87 47 78 C76 62 80 30 111 32 S155 58 198 45 S254 27 300 30 V96H0Z" fill="currentColor" opacity=".12"/>
      <path d="M0 91 Q30 87 47 78 C76 62 80 30 111 32 S155 58 198 45 S254 27 300 30" stroke="currentColor" strokeWidth="2.8"/>
    </svg>
    <div className="lp-dates"><span>16.11</span><span>23.11</span><span>30.11</span><span>07.12</span><span>15.12</span></div>
  </Panel>;
}

function SampleRows({ role }: { role: Role }) {
  const list = {
    HR: ["Анна Ким", "Арман Алиев", "Мария Орлова"],
    MANAGER: ["Анна Ким", "Арман Алиев", "Мария Орлова"],
    EMPLOYEE: ["Обновить отчёт", "Проверить план", "Подготовить смету"],
    DIRECTOR: [],
  }[role];
  return <Panel title={role === "HR" ? "Очередь согласования" : role === "MANAGER" ? "Нагрузка команды" : "Мои задачи на сегодня"}>
    {list.map((name, index) => <div className="lp-row" key={name}>
      {role === "EMPLOYEE" ? <CheckSquare/> : <Avatar name={name}/>}{name}
      <span>{role === "MANAGER" ? "Задач: " + (5 - index) : <Badge value={role === "HR" ? "PENDING" : "HIGH"}/>}</span>
    </div>)}
  </Panel>;
}

// Read-only compositions of the workspace primitives. No links, session or API calls.
export function Dashboard({ role, phone = false }: { role: Role; phone?: boolean }) {
  const { name, metrics } = snapshots[role];
  const items = sidebarDestinations(destinations(role), role);
  return <div className="lp-display" lang="ru" aria-hidden="true">
    <div className="lp-console">
      {!phone && <div className="lp-rail">
        <b><i className="brand-mark"/>Enterprise OS</b>
        {items.map(({ label, icon: Icon, group }, index) => <div key={label}>
          {group !== items[index - 1]?.group && <small>{group}</small>}
          <span><Icon/>{label}</span>
        </div>)}
      </div>}
      <div className="lp-board">
        <div className="lp-toolbar">
          {phone ? <><Menu/><i className="brand-mark"/></> : <><PanelLeft/>{items[0].label}<span><Search/>Поиск разделов</span><b><Plus/>Создать</b></>}
          <Bell/>{!phone && <Moon/>}<Avatar name={name + " К."}/>
        </div>
        <div className="lp-welcome">Добро пожаловать, {name}!
          {!phone && role !== "EMPLOYEE" && <small><CalendarDays/>16.11.2026　—　15.12.2026</small>}
        </div>
        <div className="lp-metrics">
          {metrics.slice(0, phone ? 2 : 4).map(([title, value, Icon, color]) =>
            <Stat key={title} title={title} value={value} icon={<Icon/>} color={color}/>)}
        </div>
        <div className="lp-plots">
          {role === "DIRECTOR" || role === "MANAGER" ? <Trend/> : <SampleRows role={role}/>}
          {!phone && (role === "DIRECTOR" ? <Panel title="Статусы проектов">
            <div className="lp-status">
              <div className="lp-ring"><strong>18</strong></div>
              <div><span>В срок　12</span><span>Есть риск　3</span><span>Отставание　3</span></div>
            </div>
          </Panel> : role === "MANAGER" ? <SampleRows role={role}/> :
            <Panel title={role === "HR" ? "Сотрудники по отделам" : "Мои заявления"}>
              {(role === "HR" ? ["Продажи", "Снабжение", "Управление"] : ["Ежегодный отпуск", "Отпуск без оплаты"]).map((label, index) =>
                <div key={label} className="lp-row">{label}<span>{role === "HR" ? [62, 42, 20][index] : <Badge value="APPROVED"/>}</span></div>)}
            </Panel>)}
        </div>
      </div>
    </div>
  </div>;
}

export function Devices() {
  return <figure className="lp-devices">
    <div className="lp-laptop"><Dashboard role="DIRECTOR"/></div>
    <div className="lp-base"/>
    <div className="lp-phone"><Dashboard role="DIRECTOR" phone/></div>
    <figcaption className="eos-sr">Desktop and mobile director dashboards with synthetic project and task metrics.</figcaption>
  </figure>;
}
