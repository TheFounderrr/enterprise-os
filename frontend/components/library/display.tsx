import type { ReactNode } from "react";
import { Badge, Card, type Tone } from "../foundation";

export function initials(name: string) {
  return name.trim().split(/\s+/).slice(0, 2).map(part => Array.from(part)[0]).join("");
}

export function Avatar({ name, decorative, className = "" }: {
  name: string; decorative?: boolean; className?: string;
}) {
  return <span className={`eos-avatar ${className}`} role={decorative ? undefined : "img"}
    aria-label={decorative ? undefined : name} aria-hidden={decorative || undefined}>{initials(name)}</span>;
}

export function StatusBadge({ tone, children }: { tone: Tone; children: string }) {
  return <Badge tone={tone}><span aria-hidden className="eos-dot"/>{children}</Badge>;
}

export function MetricCard({ label, value, detail, icon }: {
  label: string; value: ReactNode; detail?: string; icon?: ReactNode;
}) {
  return <Card className="eos-metric">
    <div>{label}{icon && <span aria-hidden>{icon}</span>}</div>
    <strong>{value}</strong>
    {detail && <small>{detail}</small>}
  </Card>;
}
