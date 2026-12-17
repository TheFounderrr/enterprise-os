"use client";

import Link from "next/link";

import { dateText, type Project, type Employee } from "./data";
import { Badge, DataRow, Empty, Table } from "./ui";


export function ProjectTable({projects,people}: { projects: Project[]; people?:Employee[] }) {
  if (!projects.length) return <Empty>Проекты пока не добавлены</Empty>;
  return <Table headers={["Проект", "Прогресс", "Срок", "Статус", ...(people ? ["Задачи","Исполнители"] : [])]}>{projects.map(project =>
    <DataRow key={project.id} cells={[
      <Link key="name" className="project-link" href={"/projects/" + project.id}>
        <span><b>{project.name}</b>{people && <small>{project.description}</small>}</span>
      </Link>,
      <div key="progress"><strong>{project.progress}%</strong><div className="progress"><i style={{width:project.progress+"%"}}/></div></div>,
      dateText(project.deadline), <Badge key="status" value={project.status}/>,
      ...(people ? [project.task_count+" · "+project.overdue_count+" просрочено",
        project.assignee_ids.map(id=>people.find(p=>p.id===id)?.name).filter(Boolean).join(", ") || "—"] : []),
    ]}/>)}</Table>;
}
