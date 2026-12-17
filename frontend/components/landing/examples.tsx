"use client";

import { useState } from "react";
import { ArrowUpRight } from "lucide-react";
import { Avatar, StatusBadge } from "../library/display";
import { Dialog } from "../library/overlays";

const examples = {
  people: [
    ["Anna Kim", "Designer · Product", "Employee"],
    ["Daniyar Aliyev", "Team lead · Product", "Manager"],
    ["Maria Orlova", "Recruiter · People", "HR"],
  ],
  projects: [
    ["Office move", "Facilities · 9 of 12 tasks", "75%"],
    ["New hire guide", "People · 4 of 5 tasks", "80%"],
    ["Website update", "Product · 6 of 10 tasks", "60%"],
  ],
  tasks: [
    ["Review wireframes", "Anna Kim · 16 Dec", "High"],
    ["Prepare release notes", "Daniyar Aliyev · 18 Dec", "Medium"],
    ["Update checklist", "Maria Orlova · 19 Dec", "Low"],
  ],
  analytics: [
    ["Company", "82 of 100 planned tasks completed", "82%"],
    ["Product", "45 of 50 completed", "90%"],
    ["Operations", "37 of 50 completed", "74%"],
  ],
  structure: [
    ["Company", "Director · Ilyas Kairatov", "124 people"],
    ["Product", "Reports to the director", "50 people"],
    ["Design", "Part of Product", "8 people"],
  ],
  leave: [
    ["Annual leave", "Anna Kim · 4–8 Jan", "Approved"],
    ["Morning shift", "Daniyar Aliyev · 5 Jan", "08:00–16:00"],
    ["Annual leave", "Maria Orlova · 11–15 Jan", "Pending"],
  ],
} as const;

export function FeatureExample({ kind, title }: { kind: keyof typeof examples; title: string }) {
  const [open, setOpen] = useState(false);
  return <>
    <button type="button" className="lp-example-open" aria-label={"Preview " + title}
      aria-haspopup="dialog" onClick={() => setOpen(true)}><ArrowUpRight size={16} aria-hidden/></button>
    {open && <Dialog title={title} closeLabel="Close preview" className="lp-example"
      description="Read-only example with synthetic data" onDismiss={() => setOpen(false)}>
      <ul>
        {examples[kind].map(([label, detail, value], index) =>
          <li key={detail} data-level={kind === "structure" ? index : undefined}>
            {kind === "people" && <Avatar name={label} decorative/>}
            <div><strong>{label}</strong><small>{detail}</small></div>
            {kind === "projects" || kind === "analytics" ?
              <span className="lp-progress">{value}<progress value={parseInt(value, 10)} max={100} aria-label={label}/></span> :
              <StatusBadge tone={value === "Approved" ? "success" : value === "Pending" ? "warning" : "neutral"}>{value}</StatusBadge>}
          </li>)}
      </ul>
    </Dialog>}
  </>;
}
