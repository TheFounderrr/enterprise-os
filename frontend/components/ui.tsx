"use client";

import { createContext, useContext, type ReactNode } from "react";
import { Avatar as ProfileAvatar } from "./library/display";
import { Dialog as Modal } from "./library/overlays";
import { Inbox, LoaderCircle } from "lucide-react";
import { labels } from "./data";

export function Badge({ value }: { value: string }) {
  return <span className={"badge badge-" + value.toLowerCase()}>{labels[value] || value}</span>;
}
export function Avatar({ name }: { name: string }) {
  return <ProfileAvatar name={name} decorative className="avatar"/>;
}
export function Empty({ children = "Здесь пока нет записей" }: { children?: ReactNode }) {
  return <div className="empty" role="status"><Inbox size={22} aria-hidden />{children}</div>;
}
export function LoadFailure({ message, retry }: { message: string; retry: () => void }) {
  return <div className="error banner" role="alert">{message}<button onClick={retry}>Повторить загрузку</button></div>;
}

export function Loading() {
  return <div className="empty" role="status"><LoaderCircle className="spin" size={23} />Загрузка…</div>;
}
export function Panel({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  return <section className="panel"><div className="panel-head"><h2>{title}</h2>{action}</div>{children}</section>;
}
const Columns = createContext<string[]>([]);

export function DataRow({ cells }: { cells: ReactNode[] }) {
  const headers = useContext(Columns);
  return <tr>{cells.map((cell,index) => <td key={headers[index]}>
    <span className="cell-label" aria-hidden>{headers[index]}</span>
    <div className="cell-value">{cell}</div>
  </td>)}</tr>;
}

export function Table({ headers, children }: { headers: string[]; children: ReactNode }) {
  return <Columns.Provider value={headers}><div className="table-scroll"><table><thead><tr>{headers.map(title => <th key={title} scope="col">{title}</th>)}</tr></thead><tbody>{children}</tbody></table></div></Columns.Provider>;
}
export function Dialog({ title, close, children }: { title: string; close: () => void; children: ReactNode }) {
  return <Modal title={title} onDismiss={close}>{children}</Modal>;
}
export function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="field"><span>{label}</span>{children}</label>;
}
export function Stat({ title, value, icon, detail, color = "blue" }: {title:string; value: ReactNode; icon:ReactNode; detail?:string; color?:string}) {
  return <div className="stat"><span className={"tile " + color}>{icon}</span><div><p>{title}</p><strong>{value}</strong>{detail && <small>{detail}</small>}</div></div>;
}
