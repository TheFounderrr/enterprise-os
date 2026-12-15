"use client";

import { useRef, type ReactNode } from "react";
import { CircleAlert, CircleCheck, Inbox, Info, TriangleAlert, X } from "lucide-react";
import { Button, IconButton, Skeleton } from "../foundation";

const icons = { info: Info, success: CircleCheck, error: CircleAlert, warning: TriangleAlert };
type Notice = { tone?: keyof typeof icons; children: ReactNode };

export function Alert({ tone = "info", children }: Notice) {
  const Icon = icons[tone];
  return <div className="eos-notice" data-tone={tone} role={tone === "error" ? "alert" : "status"}>
    <Icon aria-hidden size={18}/><div>{children}</div>
  </div>;
}

// Keep mounted so assistive technology observes live-region updates.
export function Toast({ children, tone = "success", onDismiss }: Notice & { onDismiss: () => void }) {
  const previous = useRef<HTMLElement | null>(null);
  return <div className="eos-toast" role="region" aria-label="Уведомления" data-tone={tone}>
    <div role="status" aria-atomic="true">{children}</div>
    {children && <IconButton label="Закрыть уведомление" size="sm" variant="ghost"
      onFocus={event => { previous.current = event.relatedTarget instanceof HTMLElement ? event.relatedTarget : null; }}
      onClick={() => { previous.current?.focus(); onDismiss(); }}>
      <X size={16}/>
    </IconButton>}
  </div>;
}

export function EmptyState({ children = "Здесь пока нет записей", action }: {
  children?: ReactNode; action?: ReactNode;
}) {
  return <div className="eos-state">
    <Inbox size={24} aria-hidden/><div role="status">{children}</div>{action}
  </div>;
}

export function ErrorState({ children, onRetry }: { children: ReactNode; onRetry?: () => void }) {
  return <div className="eos-state">
    <Alert tone="error">{children}</Alert>
    {onRetry && <Button variant="outline" onClick={onRetry}>Повторить</Button>}
  </div>;
}

export function LoadingState({ label = "Загрузка…" }: { label?: string }) {
  return <div role="status" className="eos-state">
    {label}<Skeleton/><Skeleton/>
  </div>;
}
