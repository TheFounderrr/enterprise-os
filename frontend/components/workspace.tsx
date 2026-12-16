"use client";

import { demoMailNotice, useHostedDemo } from "./hosted-demo";
import { Suspense, useCallback, useEffect, useState, type FormEvent } from "react";
import { usePathname, useRouter } from "next/navigation";
import { X } from "lucide-react";
import { workspacePath } from "./shell/navigation";
import { ApplicationShell } from "./shell/application-shell";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { api, dateKey, offset, type Department, type Employee, type Note, type Overview, type Project, type RequestRow, type Task, type User } from "./data";
import { Dialog, Field, Loading } from "./ui";
import { Button, Card, FormField, Input } from "./foundation";
import { ThemeSwitch } from "./theme";
import RoleDashboard from "./role-dashboard";
import { Section } from "./sections";
import { Editor } from "./editor";

const workspaceSubtitle = {DIRECTOR:"Операционная сводка компании", HR:"Кадровые процессы, график и согласования", MANAGER:"Сроки, задачи и загрузка команды", EMPLOYEE:"Ваши задачи, заявления и рабочий график"};
const welcome = {DIRECTOR:"Панель директора", HR:"Панель HR", MANAGER:"Панель руководителя", EMPLOYEE:"Личный кабинет"};
const loginSchema = z.object({email:z.string().email("Введите корректный email"),password:z.string()});

function Brand() {
  return <div className="brand"><span className="brand-mark" aria-hidden="true"/><div><b>Enterprise OS</b><small>Рабочее пространство</small></div></div>;
}

function SignIn({done}: {done:()=>void}) {
  const hostedDemo = useHostedDemo();
  const [mode,setMode] = useState<"login"|"recover"|"reset"|"invite">("login");
  const [token,setToken] = useState("");
  const [error,setError] = useState("");
  const [message,setMessage] = useState("");
  const {register,handleSubmit,formState:{errors,isSubmitting}} = useForm<z.infer<typeof loginSchema>>({resolver:zodResolver(loginSchema),defaultValues:{email:"",password:""}});
  useEffect(() => {
    const params = new URLSearchParams(window.location.hash.slice(1));
    const invite = params.get("invite");
    const key = invite ?? params.get("reset");
    if (key) {setMode(invite ? "invite" : "reset"); setToken(key); window.history.replaceState(null,"",window.location.pathname);}
  }, []);
  async function send(email:string,password:string) {
    setError(""); setMessage("");
    try {
      if (mode === "login") { await api("/auth/login","POST",{email,password}); done(); }
      if (mode === "recover") { await api("/auth/recover","POST",{email}); setMessage("Если учётная запись существует, проверьте почту."); }
      if (mode === "reset") { await api("/auth/reset","POST",{token,password}); setMode("login"); setMessage("Пароль изменён. Войдите с новым паролем."); }
      if (mode === "invite") { await api("/auth/invitations/accept","POST",{token,password}); setToken(""); setMode("login"); setMessage("Учётная запись активирована. Войдите с новым паролем."); }
    } catch (e) {setError((e as Error).message);}
  }
  return <main className="login"><ThemeSwitch className="login-theme"/>
    <Card className="login-card"><Brand/><h1>{mode === "login" ? "Вход в систему" : mode === "recover" ? "Восстановление доступа" : mode === "invite" ? "Активация учётной записи" : "Новый пароль"}</h1>
      {hostedDemo && mode === "recover" && <p className="form-note">{demoMailNotice}</p>}
      <form onSubmit={mode === "reset" || mode === "invite" ? (e:FormEvent<HTMLFormElement>) => {e.preventDefault(); void send("",String(new FormData(e.currentTarget).get("new")));} : handleSubmit(v => send(v.email,v.password))}>
        {(mode === "login" || mode === "recover") && <FormField label="Email" error={errors.email?.message}><Input {...register("email")} type="email" autoComplete="username" required/></FormField>}
        {mode === "login" && <FormField label="Пароль"><Input {...register("password")} type="password" autoComplete="current-password" required/></FormField>}
        {(mode === "reset" || mode === "invite") && <FormField label="Новый пароль"><Input name="new" type="password" autoComplete="new-password" minLength={12} maxLength={128} required/></FormField>}
        {error && <p className="error" role="alert">{error}</p>}{message && <p role="status">{message}</p>}
        <Button type="submit" loading={isSubmitting}>{mode === "login" ? "Войти" : mode === "recover" ? "Отправить ссылку" : mode === "invite" ? "Активировать" : "Сохранить пароль"}</Button>
      </form><Button variant="link" onClick={() => {setMode(mode === "login" ? "recover" : "login");setError("");setMessage("");}}>{mode === "login" ? "Забыли пароль?" : "Вернуться ко входу"}</Button>
    </Card></main>;
}

export default function Workspace() {
  const hostedDemo = useHostedDemo();
  const path = usePathname();
  const router = useRouter();
  const parts = path.split("/").filter(Boolean);
  const section = path === workspacePath ? "" : parts[0] || "";
  const id = Number(parts[1] || 0);
  const [user,setUser] = useState<User|null|undefined>(undefined);
  const [identityLink,setIdentityLink] = useState(false);
  const [error,setError] = useState("");
  const [boot,setBoot] = useState("");
  const [editor,setEditor] = useState("");
  const [editRow,setEditRow] = useState<RequestRow>();
  const [revision,setRevision] = useState(0);
  const [people,setPeople] = useState<Employee[]>([]);
  const [departments,setDepartments] = useState<Department[]>([]);
  const [projects,setProjects] = useState<Project[]>([]);
  const [tasks,setTasks] = useState<Task[]>([]);
  const [requests,setRequests] = useState<RequestRow[]>([]);
  const [notes,setNotes] = useState<Note[]>([]);
  const [overview,setOverview] = useState<Overview>();
  const [overviewKey,setOverviewKey] = useState("");
  const [overviewError,setOverviewError] = useState("");

  const [end,setEnd] = useState("");
  const [start,setStart] = useState("");
  const [department,setDepartment] = useState("");
  const loadUser = useCallback(async () => {
    setBoot("");
    try {setUser(await api<User>("/me"));} catch (e) {
      if ((e as Error).message === "Войдите в систему") setUser(null);
      else {setBoot((e as Error).message);setUser(undefined);}
    }
  },[]);
  useEffect(() => {
    const fragment = new URLSearchParams(window.location.hash.slice(1));
    setIdentityLink(Boolean(fragment.get("invite") || fragment.get("reset")));
    void loadUser();
    const expired = () => {setUser(null);setEditor("");};
    window.addEventListener("session-expired",expired);
    return () => window.removeEventListener("session-expired",expired);
  },[loadUser]);
  const userId = identityLink ? undefined : user?.id;
  const filtersKey = [userId,start,end,department,revision].join("|");
  useEffect(() => {
    if (!userId) return;
    let active = true;
    const load = async () => {
      try {
        const notifications = api("/notifications/deadlines","POST").then(() => api<Note[]>("/notifications"));
        const [a,b,c,d,e,f] = await Promise.all([api<Employee[]>("/employees"),api<Department[]>("/departments"),api<Project[]>("/projects"),api<Task[]>("/tasks"),api<RequestRow[]>("/requests"),notifications]);
        if (active) {setPeople(a);setDepartments(b);setProjects(c);setTasks(d);setRequests(e);setNotes(f);setError("");}
      } catch (e) {if (active) setError((e as Error).message);}
    };
    void load();
    return () => {active = false;};
  }, [userId,revision]);
  useEffect(() => {
    if (!userId || section) return;
    let active = true;
    const filters = new URLSearchParams();
    filters.set("end",end || dateKey());
    filters.set("start",start || offset(dateKey(),-29));
    if (department) filters.set("department",department);
    void api<Overview>("/overview?" + filters).then(r => {
      if (active) { setOverview(r); setOverviewError(""); setOverviewKey(filtersKey); }
    }).catch(e => {
      if (active) { setOverview(undefined); setOverviewError(e.message); setOverviewKey(filtersKey); }
    });
    return () => {active = false;};
  },[userId,section,start,end,department,filtersKey]);
  function refresh() {setRevision(r => r + 1);void loadUser();}
  function open(kind: string, row?: RequestRow) {
    if (hostedDemo && kind === "SICK") return;
    setEditRow(row);
    setEditor(kind);
  }
  if (boot) return <main className="login"><Card className="login-card"><Brand/><p role="alert">{boot}</p><button className="primary" onClick={loadUser}>Повторить</button></Card></main>;
  if (user === undefined) return <Loading/>;
  if (!user || identityLink) return <SignIn done={() => {setIdentityLink(false);setUser(undefined);setOverview(undefined);setPeople([]);setProjects([]);setTasks([]);setRequests([]);setNotes([]);setDepartments([]);setStart("");setEnd("");setDepartment("");refresh();router.replace(workspacePath);}}/>;
  const director = user.role === "DIRECTOR";
  const hr = user.role === "HR";
  async function markRead(noteId: number) {
    try {
      await api("/notifications/" + noteId, "PATCH");
      setNotes(rows => rows.map(note => note.id === noteId ? { ...note, read: true } : note));
    } catch (e) { setError((e as Error).message); }
  }
  async function logout() {
    try {
      await api("/auth/logout", "POST");
      setUser(null);
      router.replace(workspacePath);
    } catch (e) { setError((e as Error).message); }
  }
  return <>
    <ApplicationShell key={path} user={user} notes={notes} markRead={markRead} create={open} logout={logout}
      pending={hr ? requests.filter(r => r.status === "PENDING").length : 0}>
      {error && <div className="error banner" role="alert">{error}<button className="icon" aria-label="Закрыть сообщение" onClick={() => setError("")}><X size={17}/></button></div>}
      {!section ? <><div className="page-head"><div><span className="eyebrow">{welcome[user.role]}</span><h1>Добро пожаловать, {user.name.split(" ")[0]}!</h1><p>{workspaceSubtitle[user.role]}</p></div>
        {user.role !== "EMPLOYEE" && <div className="filters period"><Field label="С"><input type="date" value={start || offset(dateKey(),-29)} max={end || dateKey()} onChange={e => setStart(e.target.value)}/></Field><Field label="По"><input type="date" value={end || dateKey()} min={start || offset(dateKey(),-29)} onChange={e => setEnd(e.target.value)}/></Field>{(director || hr) && <Field label="Отдел"><select value={department} onChange={e => setDepartment(e.target.value)}><option value="">Все отделы</option>{departments.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}</select></Field>}</div>}
        </div>{overviewKey !== filtersKey ? <div className="stats" role="status" aria-label="Загрузка показателей">{Array.from({length:4},(_,index)=><div className="stat skeleton" key={index}/>)}</div> : overview ? <RoleDashboard user={user} data={overview} requests={requests} people={people} notes={notes} departmentId={department} dateStart={start || offset(dateKey(),-29)} dateEnd={end || dateKey()} department={departments.find(d => d.id === user.department_id)?.name} open={open}/> : <div className="panel" role="alert"><p>{overviewError}</p><button onClick={refresh}>Повторить загрузку</button></div>}</> :
        <Suspense fallback={<Loading/>}><Section key={path} {...{section,id,user,people,departments,projects,tasks,requests,open,refresh,revision}}/></Suspense>}
    </ApplicationShell>
    {editor && <Dialog title={({LEAVE:"Заявление на отпуск",SICK:"Оформление больничного",task:"Новая задача",employee:"Новый сотрудник",project:"Новый проект",department:"Новый отдел",shift:"Назначение смены"} as Record<string,string>)[editor] || (editor.startsWith("shift:") ? "Изменить смену" : "Редактирование профиля")} close={() => setEditor("")}>
      <Editor kind={editor} row={editRow} user={user} people={people} projects={projects} departments={departments} close={() => setEditor("")} saved={() => {setEditor("");refresh();}}/>
    </Dialog>}
  </>;
}
