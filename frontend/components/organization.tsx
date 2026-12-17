"use client";

import Link from "next/link";
import { Pagination } from "./library/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { api, labels, type Department, type Employee, type Role } from "./data";
import { Avatar, Badge, DataRow, Empty, Field, Loading, Panel, Table } from "./ui";

type Node = Department & {description?:string; revision?:number; archived_at?:string|null};
type Page<T> = {items:T[];next_cursor:number|null};

function CursorNav({ label, cursor, next, onPage }: {
  label: string; cursor?: number; next?: number | null; onPage: (after?: number) => void;
}) {
  return <Pagination label={label} onFirst={cursor ? () => onPage() : undefined}
    onNext={next ? () => onPage(next) : undefined}/>;
}

export function useOrganizationRead<T>(path:string,revision:number) {
  const [result,setResult] = useState<{path:string;revision:number;data?:T;error?:string}>();
  useEffect(() => {
    let current = true;
    void api<T>(path).then(data => {if (current) setResult({path,revision,data});})
      .catch(error => {if (current) setResult({path,revision,error:error.message});});
    return () => {current = false;};
  },[path,revision]);
  return result?.path === path && result.revision === revision ? result : undefined;
}

export function Directory({revision,initialDepartment}: {revision:number;initialDepartment:string}) {
  const [query,setQuery] = useState("");
  const [department,setDepartment] = useState(initialDepartment);
  const [workingStatus,setWorkingStatus] = useState("");
  const [cursor,setCursor] = useState<number>();
  const departments = useOrganizationRead<Department[]>("/organization/directory-departments",revision);
  const params = new URLSearchParams({q:query});
  if (department) params.set("department_id",department);
  if (workingStatus) params.set("working_status",workingStatus);
  if (cursor) params.set("after",String(cursor));
  const result = useOrganizationRead<Page<Employee>>("/directory?" + params,revision);
  return <Panel title="Справочник">
    <form className="filters" onSubmit={event => {
      event.preventDefault();
      const fields = new FormData(event.currentTarget);
      setQuery(String(fields.get("q")));setDepartment(String(fields.get("department")));
      setWorkingStatus(String(fields.get("working_status")));setCursor(undefined);
    }}>
      <Field label="Поиск"><input name="q" maxLength={120} placeholder="Имя или должность"/></Field>
      <Field label="Отдел"><select name="department" defaultValue={initialDepartment}>
        <option value="">Все отделы</option>
        {departments?.data?.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}
      </select></Field>
      <Field label="Рабочий статус"><select name="working_status"><option value="">Все статусы</option>
        {["WORKING","ABSENT","OFF"].map(status => <option key={status} value={status}>{labels[status]}</option>)}
      </select></Field>
      <button className="primary" type="submit">Найти</button>
    </form>
    {departments?.error && <p role="alert">{departments.error}</p>}
    {!result ? <Loading/> : result.error ? <p role="alert">{result.error}</p> : result.data?.items.length ?
      <Table headers={["Сотрудник","Должность","Отдел","Рабочий статус"]}>
        {result.data.items.map(person => <DataRow key={person.id} cells={[
          <Link key="profile" className="project-link" href={"/employees/"+person.id}><Avatar name={person.name}/><b>{person.name}</b></Link>,
          person.position || "—", departments?.data?.find(d=>d.id===person.department_id)?.name || "—",
          person.working_status ? <Badge key="status" value={person.working_status}/> : "—",
        ]}/>)}
      </Table> : <Empty>Сотрудники не найдены</Empty>}
    <CursorNav label="Страницы справочника" cursor={cursor} next={result?.data?.next_cursor} onPage={setCursor}/>
  </Panel>;
}

function DepartmentControls({row,parent,role,refresh}: {row?:Node;parent?:number;role:Role;refresh:()=>void}) {
  const [error,setError] = useState("");
  const [busy,setBusy] = useState(false);
  const [preview,setPreview] = useState<{revision:number;action:string;parent_id:number|null}>();
  const [warnings,setWarnings] = useState<string[]>([]);
  const base = "/organization/departments/" + row?.id;
  async function send(path:string,method:string,body:object,inspect=false) {
    setBusy(true);setError("");
    if (inspect) {setWarnings([]);setPreview(undefined);}
    try {
      const result = await api<{blockers:string[]}>(path,method,body);
      if (inspect) {
        setWarnings(result.blockers);
        if (!result.blockers.length) setPreview(body as typeof preview);
      } else {
        setPreview(undefined);refresh();
      }
    } catch (failure) {setError((failure as Error).message);} finally {setBusy(false);}
  }
  function metadata(event:FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const values = {name:fields.get("name"),description:fields.get("description")};
    void send(row ? base : "/organization/departments",row ? "PATCH" : "POST",
      row ? {...values,revision:row.revision} : {...values,parent_id:parent});
  }
  const labels:Record<string,string> = {active_or_unresolved_accounts:"Сотрудники или незавершённые назначения",
    active_children:"Действующие дочерние отделы",projects:"Связанные проекты",cycle:"Цикл в структуре",
    duplicate_sibling_name:"Название уже занято"};
  return <details><summary>{row ? "Управление отделом" : parent ? "Добавить дочерний отдел" : "Создать отдел"}</summary>
    <form onSubmit={metadata}>
      <Field label="Название отдела"><input name="name" defaultValue={row?.name} maxLength={160} required/></Field>
      <Field label="Описание"><textarea name="description" defaultValue={row?.description} maxLength={1000}/></Field>
      <button disabled={busy}>Сохранить отдел</button>
    </form>
    {row && role === "DIRECTOR" && <form onChange={() => {setPreview(undefined);setWarnings([]);}} onSubmit={event => {
      event.preventDefault();
      const fields = new FormData(event.currentTarget);
      const action = String(fields.get("action"));
      void send(base + "/preview","POST",{action,revision:row.revision,
        parent_id:action === "reparent" && fields.get("parent") ? Number(fields.get("parent")) : null},true);
    }}>
      <Field label="Изменение структуры"><select name="action" disabled={busy}><option value="reparent">Переместить</option><option value="archive">Архивировать</option></select></Field>
      <Field label="ID родительского отдела"><input name="parent" disabled={busy} type="number" min={1} max={2147483647} placeholder="Пусто для корневого отдела"/></Field>
      <button disabled={busy}>Проверить изменение</button>
    </form>}
    {warnings.length > 0 && <ul aria-label="Препятствия">{warnings.map(code => <li key={code}>{labels[code] || code}</li>)}</ul>}
    {preview && <p role="status">{preview.action === "archive" ? "Архивировать этот отдел?" :
      preview.parent_id ? "Переместить в отдел №" + preview.parent_id + "?" : "Переместить на верхний уровень?"}
      <button disabled={busy} onClick={() => void send(base + "/structure","POST",preview)}>Подтвердить</button></p>}
    {error && <p role="alert">{error} <button onClick={refresh}>Обновить</button></p>}
  </details>;
}

function Branch({parent,role,revision,refresh}: {parent?:number;role:Role;revision:number;refresh:()=>void}) {
  const [cursor,setCursor] = useState<number>();
  const params = new URLSearchParams();
  if (parent) params.set("parent_id",String(parent));
  if (cursor) params.set("after",String(cursor));
  const result = useOrganizationRead<Page<Node>>("/organization/chart?" + params,revision);
  const admin = role === "DIRECTOR" || role === "HR";
  return <>
    {!result ? <Loading/> : result.error ? <p role="alert">{result.error}</p> : result.data?.items.length ?
      <ul className="branches">{result.data.items.map(row => <DepartmentNode key={row.id} row={row} role={role} revision={revision}
        refresh={refresh} admin={admin}/>)}</ul> : <Empty>Отделы не найдены</Empty>}
    <CursorNav label="Страницы оргструктуры" cursor={cursor} next={result?.data?.next_cursor} onPage={setCursor}/>
  </>;
}

function DepartmentNode({row,role,revision,refresh,admin}: {row:Node;role:Role;revision:number;refresh:()=>void;admin:boolean}) {
  const [expanded,setExpanded] = useState(false);
  return <li><strong>{row.name}</strong>{admin && <span> · №{row.id}</span>}
    {row.description && <p>{row.description}</p>}
    {admin && <>
      <DepartmentControls key={row.revision} row={row} role={role} refresh={refresh}/>
      {role === "DIRECTOR" && <DepartmentControls parent={row.id} role={role} refresh={refresh}/>}
      <button aria-expanded={expanded} aria-label={"Дочерние отделы: " + row.name}
        onClick={() => setExpanded(!expanded)}>{expanded ? "Свернуть" : "Дочерние отделы"}</button>
      {expanded && <Branch parent={row.id} role={role} revision={revision} refresh={refresh}/>}
    </>}
  </li>;
}

export function OrganizationChart({role,revision,refresh}: {role:Role;revision:number;refresh:()=>void}) {
  return <Panel title="Подразделения">
    {(role === "DIRECTOR" || role === "HR") && <DepartmentControls role={role} refresh={refresh}/>}
    <Branch role={role} revision={revision} refresh={refresh}/>
  </Panel>;
}
