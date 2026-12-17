"use client";

import { useHostedDemo } from "./hosted-demo";
import { Suspense, useCallback, useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { X } from "lucide-react";
import { workspacePath } from "./shell/navigation";
import { ApplicationShell } from "./shell/application-shell";
import { Authentication, AuthStatus, type IdentityLink } from "./authentication";
import { api, ApiError, dateKey, offset, type Department, type Employee, type Note, type Overview, type Project, type RequestRow, type Task, type User } from "./data";
import { Dialog, Field, Loading } from "./ui";
import RoleDashboard from "./role-dashboard";
import { Section } from "./sections";
import { Editor } from "./editor";

const workspaceSubtitle = {DIRECTOR:"Операционная сводка компании", HR:"Кадровые процессы, график и согласования", MANAGER:"Сроки, задачи и загрузка команды", EMPLOYEE:"Ваши задачи, заявления и рабочий график"};
const welcome = {DIRECTOR:"Панель директора", HR:"Панель HR", MANAGER:"Панель руководителя", EMPLOYEE:"Личный кабинет"};

export default function Workspace() {
  const hostedDemo = useHostedDemo();
  const path = usePathname();
  const router = useRouter();
  const parts = path.split("/").filter(Boolean);
  const section = path === workspacePath ? "" : parts[0] || "";
  const id = Number(parts[1] || 0);
  const [user,setUser] = useState<User|null|undefined>(undefined);
  const [identityLink, setIdentityLink] = useState<IdentityLink>();
  const [error,setError] = useState("");
  const [offline, setOffline] = useState(false);
  const [expired, setExpired] = useState(false);
  const [editor,setEditor] = useState("");
  const [editRow,setEditRow] = useState<RequestRow>();
  const [revision,setRevision] = useState(0);
  const [people,setPeople] = useState<Employee[]>([]);
  const [departments,setDepartments] = useState<Department[]>([]);
  const [projects,setProjects] = useState<Project[]>([]);
  const [tasks,setTasks] = useState<Task[]>([]);
  const [requests,setRequests] = useState<RequestRow[]>([]);
  const [notes,setNotes] = useState<Note[]>([]);
  const [loadedUser,setLoadedUser] = useState<number>();
  const [loadError,setLoadError] = useState("");
  const [saved,setSaved] = useState(false);
  useEffect(() => {
    if (!saved) return;
    const timer = window.setTimeout(()=>setSaved(false),4500);
    return ()=>window.clearTimeout(timer);
  },[saved]);
  const [overview,setOverview] = useState<Overview>();
  const [overviewKey,setOverviewKey] = useState("");
  const [overviewError,setOverviewError] = useState("");

  const [end,setEnd] = useState("");
  const [start,setStart] = useState("");
  const [department,setDepartment] = useState("");
  const loadUser = useCallback(async () => {
    setOffline(false);
    try {setUser(await api<User>("/me"));} catch (e) {
      if (e instanceof ApiError && e.status === 401) setUser(null);
      else {setOffline(true);setUser(undefined);}
    }
  },[]);
  useEffect(() => {
    const fragment = new URLSearchParams(window.location.hash.slice(1));
    const invite = fragment.get("invite");
    const token = invite || fragment.get("reset");
    if (token) {
      window.history.replaceState(window.history.state, "", window.location.pathname);
      setIdentityLink({ mode: invite ? "invite" : "reset", token });
    }
    void loadUser();
    const onExpired = () => {setExpired(true);setUser(null);setEditor("");};
    window.addEventListener("session-expired",onExpired);
    return () => window.removeEventListener("session-expired",onExpired);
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
        if (active) {setPeople(a);setDepartments(b);setProjects(c);setTasks(d);setRequests(e);setNotes(f);setLoadError("");setLoadedUser(userId);}
      } catch (e) {if (active) setLoadError((e as Error).message);}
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
    setSaved(false);
    setEditRow(row);
    setEditor(kind);
  }
  if (offline) return <AuthStatus retry={loadUser}/>;
  if (user === undefined) return <AuthStatus/>;
  if (!user || identityLink) return <Authentication expired={expired} identity={identityLink}
    clearToken={() => setIdentityLink(link => link && { ...link, token: "" })} done={() => {
    setIdentityLink(undefined);
    setExpired(false);
    setUser(undefined);
    setLoadedUser(undefined);setLoadError("");setSaved(false);
    setOverview(undefined);
    setPeople([]); setProjects([]); setTasks([]); setRequests([]); setNotes([]); setDepartments([]);
    setStart(""); setEnd(""); setDepartment("");
    refresh();
    router.replace(workspacePath);
  }}/>;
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
      {saved && <div role="status" className="save-note">Изменения сохранены<button className="icon" aria-label="Закрыть уведомление" onClick={()=>setSaved(false)}><X size={16}/></button></div>}
      {loadError && <div className="error banner" role="alert">{loadError}<button onClick={()=>{setLoadError("");refresh();}}>Повторить загрузку</button></div>}
      {loadedUser !== user.id ? (loadError ? null : <Loading/>) : !section ? <><div className="page-head"><div><span className="eyebrow">{welcome[user.role]}</span><h1>Добро пожаловать, {user.name.split(" ")[0]}!</h1><p>{workspaceSubtitle[user.role]}</p></div>
        {user.role !== "EMPLOYEE" && <div className="filters period"><Field label="С"><input type="date" value={start || offset(dateKey(),-29)} max={end || dateKey()} onChange={e => setStart(e.target.value)}/></Field><Field label="По"><input type="date" value={end || dateKey()} min={start || offset(dateKey(),-29)} onChange={e => setEnd(e.target.value)}/></Field>{(director || hr) && <Field label="Отдел"><select value={department} onChange={e => setDepartment(e.target.value)}><option value="">Все отделы</option>{departments.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}</select></Field>}</div>}
        </div>{overviewKey !== filtersKey ? <div className="stats" role="status" aria-label="Загрузка показателей">{Array.from({length:4},(_,index)=><div className="stat skeleton" key={index}/>)}</div> : overview ? <RoleDashboard user={user} data={overview} requests={requests} people={people} notes={notes} departmentId={department} dateStart={start || offset(dateKey(),-29)} dateEnd={end || dateKey()} department={departments.find(d => d.id === user.department_id)?.name} open={open}/> : <div className="panel" role="alert"><p>{overviewError}</p><button onClick={refresh}>Повторить загрузку</button></div>}</> :
        <Suspense fallback={<Loading/>}><Section key={path} {...{section,id,user,people,departments,projects,tasks,requests,open,refresh,revision}}/></Suspense>}
    </ApplicationShell>
    {editor && <Dialog title={({LEAVE:"Заявление на отпуск",SICK:"Оформление больничного",task:"Новая задача",employee:"Новый сотрудник",project:"Новый проект",department:"Новый отдел",shift:"Назначение смены"} as Record<string,string>)[editor] || (editor.startsWith("shift:") ? "Изменить смену" : "Редактирование профиля")} close={() => setEditor("")}>
      <Editor kind={editor} row={editRow} user={user} people={people} projects={projects} departments={departments} close={() => setEditor("")} saved={() => {setSaved(true);setEditor("");refresh();}}/>
    </Dialog>}
  </>;
}
