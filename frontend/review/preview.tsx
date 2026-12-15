import { useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { ArrowUpRight, Bell, CalendarDays, CheckCheck, ChevronDown, ListFilter, Plus, Users } from "lucide-react";
import {
  Alert, Avatar, Breadcrumbs, Button, Card, Checkbox, ConfirmationDialog, DataTable, DatePicker,
  DateRangePicker, Dialog, Drawer, DropdownMenu, FilterBar, FormField, IconButton, MetricCard,
  PageHeader, Popover, RadioGroup, SearchInput, SectionHeader, Select, StatusBadge, Switch,
  Tabs, Textarea, Toast, Tooltip, type Column, type DateRange, type Sort,
} from "../components/library";
import { ThemeProvider, ThemeSwitch } from "../components/theme";
import { Foundation } from "./showcase";

const staff = [
  { id: 11, name: "Айша Қанат", position: "Руководитель отдела", team: "Разработка", days: 24, away: false },
  { id: 15, name: "Илья Кедров", position: "Аналитик", team: "Продукт", days: 12, away: false },
  { id: 18, name: "Әлия Таңат", position: "Дизайнер", team: "Продукт", days: 8, away: true },
  { id: 19, name: "Егор Ветров", position: "Инженер", team: "Разработка", days: 18, away: false },
  { id: 21, name: "София Май", position: "Координатор", team: "Операции", days: 15, away: true },
  { id: 27, name: "Ғалым Нұр", position: "Специалист по кадрам", team: "Операции", days: 20, away: false },
];
type Person = typeof staff[number];
type Key = "name" | "team" | "status" | "days";
const columns: Column<Person, Key>[] = [
  { key: "name", heading: "Сотрудник", sortable: true, cell: row =>
    <div className="review-person"><Avatar name={row.name} decorative/>
      <div><b>{row.name}</b><small>{row.position}</small></div>
    </div> },
  { key: "team", heading: "Отдел", cell: row => row.team },
  { key: "status", heading: "Статус", cell: row =>
    <StatusBadge tone={row.away ? "accent" : "success"}>{row.away ? "В отпуске" : "Работает"}</StatusBadge> },
  { key: "days", heading: "Дней отпуска", sortable: true, numeric: true, cell: row => row.days },
];

// The offline fixture stands in for a page response. Never used by application routes.
function demoPage(query: string, team: string, sort: Sort<Key> | undefined, offset: number) {
  const matches = staff.filter(row => (!team || row.team === team) &&
    (row.name + " " + row.position).toLowerCase().includes(query.trim().toLowerCase()));
  if (sort) matches.sort((a, b) => {
    const order = sort.key === "days" ? a.days - b.days : a.name.localeCompare(b.name, "ru");
    return sort.direction === "ascending" ? order : -order;
  });
  return { items: matches.slice(offset, offset + 4), total: matches.length, next: matches.length > offset + 4 };
}

function Directory() {
  const [query, setQuery] = useState("");
  const [team, setTeam] = useState("");
  const [sort, setSort] = useState<Sort<Key>>();
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<number[]>([]);
  const [person, setPerson] = useState<Person>();
  const [state, setState] = useState("ready");
  const page = demoPage(query, team, sort, offset);
  function resetPage() {
    setOffset(0);
    setSelected([]);
  }
  return <div className="review-stack">
    <FilterBar label="Фильтры справочника" onSubmit={event => event.preventDefault()}>
      <SearchInput aria-label="Поиск сотрудников" placeholder="Имя или должность" value={query}
        onChange={event => { setQuery(event.target.value); resetPage(); }}/>
      <Select aria-label="Отдел" value={team} onChange={event => { setTeam(event.target.value); resetPage(); }}>
        <option value="">Все отделы</option>
        {["Разработка", "Продукт", "Операции"].map(item => <option key={item}>{item}</option>)}
      </Select>
      <DropdownMenu label="Вид таблицы" icon={<ListFilter size={16} aria-hidden/>}
        items={[["ready","С записями"],["empty","Пустая таблица"],["loading","Загрузка"],["error","Ошибка"]]
          .map(([value, label]) => ({ label, onSelect: () => setState(value) }))}/>
    </FilterBar>
    <DataTable label="Сотрудники" columns={columns} rows={state === "empty" ? [] : page.items}
      rowKey={row => row.id} sort={sort} onSort={value => { setSort(value); resetPage(); }}
      loading={state === "loading"} empty="Сотрудники не найдены"
      error={state === "error" ? "Не удалось загрузить справочник" : undefined} onRetry={() => setState("ready")}
      actions={row => <IconButton variant="ghost" label={"Профиль — " + row.name} onClick={() => setPerson(row)}>
        <ArrowUpRight size={17}/>
      </IconButton>}
      selection={{
        isSelected: row => selected.includes(row.id),
        label: row => "Выбрать — " + row.name,
        onChange: (row, checked) => setSelected(ids => checked ? [...ids, row.id] : ids.filter(id => id !== row.id)),
      }}
      pagination={state !== "ready" || !page.total ? undefined : {
        label: "Страницы справочника",
        summary: selected.length ? "Выбрано " + selected.length :
          `${offset + 1}–${offset + page.items.length} из ${page.total} сотрудников`,
        onFirst: offset ? resetPage : undefined,
        onNext: page.next ? () => { setOffset(offset + 4); setSelected([]); } : undefined,
      }}/>
    {person && <Drawer title="Профиль сотрудника" onDismiss={() => setPerson(undefined)}>
      <div className="review-stack">
        <div className="review-person"><Avatar name={person.name} decorative/>
          <div><b>{person.name}</b><small>{person.position} · {person.team}</small></div>
        </div>
        <MetricCard label="Доступно дней отпуска" value={person.days} detail="Текущий год"/>
        <Alert>Синтетический профиль доступен только для просмотра.</Alert>
      </div>
    </Drawer>}
  </div>;
}

function LeaveForm({ finish }: { finish: (message: string) => void }) {
  const [range, setRange] = useState<DateRange>({ start: "2027-02-15", end: "2027-02-22" });
  const [kind, setKind] = useState("annual");
  return <form className="review-stack" onSubmit={event => {
    event.preventDefault();
    finish("Черновик проверен. Данные не отправлялись.");
  }}>
    <RadioGroup label="Тип отпуска" name="kind" value={kind} onChange={setKind}
      options={[{ value: "annual", label: "Ежегодный" }, { value: "other", label: "Без оплаты" }]}/>
    <DateRangePicker label="Период отпуска" value={range} onChange={setRange} required/>
    <FormField label="Замещающий сотрудник">
      <Select name="replacement">{staff.slice(1).map(row => <option key={row.id}>{row.name}</option>)}</Select>
    </FormField>
    <FormField label="Комментарий" hint="До 240 символов">
      <Textarea maxLength={240} placeholder="Кому переданы задачи?"/>
    </FormField>
    <Checkbox label="Проверил даты" required/>
    <Button type="submit">Проверить черновик</Button>
  </form>;
}

function Preview() {
  const [tab, setTab] = useState("people");
  const [dialog, setDialog] = useState<"leave" | "confirm" | null>(null);
  const [message, setMessage] = useState("");
  const [unread, setUnread] = useState(true);
  const close = () => setDialog(null);
  const reminder = useRef<HTMLInputElement>(null);
  return <>
    <header id="top">
      <span className="review-mark" aria-hidden/><strong>Enterprise OS</strong>
      <span className="review-note">Компоненты · локальный просмотр</span>
      <ThemeSwitch/>
    </header>
    <main>
      <div className="review-stack">
        <Breadcrumbs items={[{ href: "#top", label: "Рабочая область" }]} current="Команда"/>
        <PageHeader title="Команда" description="Демонстрационная компания · Синтетические данные" actions={<>
          <Popover label="Сводка" icon={<ChevronDown size={14} aria-hidden/>}>
            <div className="review-stack">
              <SectionHeader title="Занятость команды"/>
              <p>Четыре сотрудника на работе, двое в отпуске.</p>
              <Switch label="Показывать напоминания" defaultChecked/>
            </div>
          </Popover>
          <Button onClick={() => setDialog("leave")}><Plus size={16} aria-hidden/>Заявление</Button>
        </>}/>
        <div className="review-stats">
          <MetricCard label="Сотрудники" icon={<Users size={18}/>} value="6" detail="В трёх отделах"/>
          <MetricCard label="В отпуске" icon={<CalendarDays size={18}/>} value="2" detail="По графику"/>
          <MetricCard label="Уведомления" icon={<Bell size={18}/>} value={unread ? "1" : "0"} detail="Непрочитанные"/>
        </div>
        <Card className="review-panel">
          <Tabs label="Разделы команды" value={tab} onChange={setTab} items={[
            { id: "people", label: "Справочник", content: <Directory/> },
            { id: "notifications", label: "Уведомления", content:
              <div className="review-stack">
                <SectionHeader title="Заявления" actions={<Button variant="secondary" disabled={!unread}
                  onClick={() => setDialog("confirm")}><CheckCheck size={16} aria-hidden/>Отметить прочитанным</Button>}/>
                <Alert tone={unread ? "info" : "success"}>Заявление на отпуск согласовано. {unread ? "Новое" : "Прочитано"}</Alert>
                <Switch ref={reminder} label="Напоминания в приложении" defaultChecked/>
                <Switch label="Уведомления по почте" disabled/>
                <FormField label="Напомнить с"><DatePicker defaultValue="2027-02-10"/></FormField>
              </div> },
            { id: "fields", label: "Поля", content: <div className="review-stack">
              <SectionHeader title="Доступность полей" actions={<Tooltip label="О датах" text="Даты задаются без часового пояса."/>}/>
              <FormField label="Дата начала" hint="Выберите дату в 2027 году">
                <DatePicker required min="2027-01-01" max="2027-12-31"/>
              </FormField>
              <FormField label="Доступ" hint="Только просмотр"><Select disabled><option>Сотрудник</option></Select></FormField>
              <FormField label="Причина" error="Добавьте пояснение"><Textarea required/></FormField>
              <Alert tone="warning">Пример незаполненной формы</Alert>
            </div> },
          ]}/>
        </Card>
      </div>
      <Foundation/>
    </main>
    {dialog === "leave" && <Dialog title="Заявление на отпуск" onDismiss={close}>
      <LeaveForm finish={text => { close(); setMessage(text); }}/>
    </Dialog>}
    {dialog === "confirm" && <ConfirmationDialog title="Отметить прочитанным?"
      description="Изменение будет видно только в локальном примере." confirmLabel="Подтвердить"
      onDismiss={close} onConfirm={() => { setUnread(false); close(); setMessage("Уведомление прочитано"); requestAnimationFrame(() => reminder.current?.focus()); }}/>}
    <Toast onDismiss={() => setMessage("")}>{message}</Toast>
  </>;
}

if (location.hash === "#light" || location.hash === "#dark") {
  try { localStorage.setItem("enterprise-theme", location.hash.slice(1)); } catch { /* Storage is optional. */ }
}

createRoot(document.getElementById("preview")!).render(<ThemeProvider><Preview/></ThemeProvider>);
