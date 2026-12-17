"use client";

import { useEffect, useState } from "react";
import { ArrowRight, Menu, Github } from "lucide-react";
import { IconButton } from "../foundation";
import { Drawer } from "../library/overlays";
import { Tabs } from "../library/navigation";
import { workspacePath } from "../shell/navigation";
import { Dashboard } from "./preview";

const links = ["Product", "Features", "Security", "About"];

export function MenuLinks({ close }: { close?: () => void }) {
  return links.map(label => <a key={label} href={"#" + label.toLowerCase()} onClick={close}>{label}</a>);
}

export function MobileNav() {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (!open) return;
    const desktop = matchMedia("(min-width: 1024px)");
    const close = () => setOpen(false);
    desktop.addEventListener("change", close);
    return () => desktop.removeEventListener("change", close);
  }, [open]);
  return <>
    <IconButton variant="ghost" label="Open menu" className="lp-menu" aria-haspopup="dialog"
      aria-expanded={open} onClick={() => setOpen(true)}><Menu size={22}/></IconButton>
    {open && <Drawer title="Enterprise OS" closeLabel="Close menu" className="lp-drawer" onDismiss={() => setOpen(false)}>
      <nav aria-label="Mobile">
        <MenuLinks close={() => setOpen(false)}/>
        <a href="https://github.com/TheFounderrr/enterprise-os">GitHub <Github size={17}/></a>
        <a href={workspacePath}>Sign in <ArrowRight size={17}/></a>
        <a className="lp-action lp-primary" href={workspacePath}>Get Started <ArrowRight size={17}/></a>
      </nav>
    </Drawer>}
  </>;
}

const roles = [
  ["DIRECTOR", "Director", "See the whole company", "Track headcount, project status and overdue work. Compare actual task completion with the plan and review results by department.", "124 employees · 18 active projects · 82% completion"],
  ["HR", "HR", "Plan time away", "Find employees in the directory, review leave requests and check the shift schedule before making a decision.", "3 requests awaiting review · 4 employees on leave"],
  ["MANAGER", "Manager", "Balance the team’s workload", "Review assignments for direct reports, check deadlines and assign tasks within the team.", "12 team members · 24 active tasks"],
  ["EMPLOYEE", "Employee", "Plan your working day", "See today’s tasks and your next shift, check your leave balance and follow the status of your requests.", "6 active tasks · 18 days of leave available"],
] as const;

export function RoleShowcase() {
  const [role, setRole] = useState("DIRECTOR");
  return <Tabs label="Workspace roles" value={role} onChange={setRole}
    items={roles.map(([id, label, heading, text, summary]) => ({
      id, label, content: <div className="lp-role" key={id}>
        <div><h3>{heading}</h3><p>{text}</p><small>Sample data</small><p>{summary}</p></div>
        <Dashboard role={id}/>
      </div>,
    }))}/>;
}
