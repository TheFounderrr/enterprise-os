"use client";

import { useId, type ReactNode } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "../foundation";

export type PaginationProps = {
  label: string;
  onFirst?: () => void;
  onNext?: () => void;
  busy?: boolean;
  summary?: string;
};

export function Pagination({ label, onFirst, onNext, busy, summary }: PaginationProps) {
  if (!onFirst && !onNext && !summary) return null;
  return <nav aria-label={label} className="eos-pagination">
    {summary && <span role="status">{summary}</span>}
    <div className="eos-actions">
      <Button size="sm" variant="outline" disabled={busy || !onFirst} onClick={onFirst}>
        <ChevronLeft size={14} aria-hidden />Первая страница
      </Button>
      <Button size="sm" variant="outline" disabled={busy || !onNext} onClick={onNext}>
        Далее<ChevronRight size={14} aria-hidden />
      </Button>
    </div>
  </nav>;
}

export function Breadcrumbs({ items, current, renderLink }: {
  items: readonly { label: string; href: string }[];
  current: string;
  renderLink?: (item: { label: string; href: string }) => ReactNode;
}) {
  return <nav className="eos-crumbs" aria-label="Навигационная цепочка">
    <ol>
      {items.map(item => <li key={item.href}>
        {renderLink ? renderLink(item) : <a href={item.href}>{item.label}</a>}<ChevronRight size={14} aria-hidden />
      </li>)}
      <li aria-current="page">{current}</li>
    </ol>
  </nav>;
}

type Tab = { id: string; label: string; content: ReactNode; disabled?: boolean };

export function Tabs({ label, items, value, onChange }: {
  label: string;
  items: readonly Tab[];
  value: string;
  onChange: (value: string) => void;
}) {
  const group = useId();
  const enabled = items.filter(tab => !tab.disabled);
  const current = enabled.find(tab => tab.id === value) ?? enabled[0];
  if (!current) return null;
  return <div className="eos-tabs">
    <div role="tablist" aria-label={label}>
      {items.map((tab, index) => <button key={tab.id} type="button" role="tab"
        id={group + "-tab-" + index} aria-controls={group + "-panel-" + index}
        aria-selected={tab === current} disabled={tab.disabled} tabIndex={tab === current ? 0 : -1}
        onClick={() => onChange(tab.id)}
        onKeyDown={event => {
          const position = enabled.indexOf(tab);
          const targets: Record<string, number> = {
            ArrowLeft: (position + enabled.length - 1) % enabled.length,
            ArrowRight: (position + 1) % enabled.length,
            Home: 0, End: enabled.length - 1,
          };
          const next = enabled[targets[event.key]];
          if (!next) return;
          event.preventDefault();
          document.getElementById(group + "-tab-" + items.indexOf(next))?.focus();
          onChange(next.id);
        }}>{tab.label}</button>)}
    </div>
    {items.map((tab, index) => <div key={tab.id} role="tabpanel" id={group + "-panel-" + index}
      aria-labelledby={group + "-tab-" + index} hidden={tab !== current} tabIndex={0}>
      {tab === current && tab.content}
    </div>)}
  </div>;
}
