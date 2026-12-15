import type { ComponentPropsWithoutRef, ReactNode } from "react";

type HeadingProps = { title: string; description?: string; actions?: ReactNode };

function Heading({ title, description, actions, level: Level }: HeadingProps & { level: "h1" | "h2" }) {
  return <div className="eos-heading">
    <div>
      <Level>{title}</Level>
      {description && <p>{description}</p>}
    </div>
    {actions && <div className="eos-actions">{actions}</div>}
  </div>;
}

export function PageHeader(props: HeadingProps) {
  return <Heading {...props} level="h1"/>;
}

export function SectionHeader(props: HeadingProps) {
  return <Heading {...props} level="h2"/>;
}

export function FilterBar({ label, className = "", ...props }: ComponentPropsWithoutRef<"form"> & { label: string }) {
  return <form {...props} className={`eos-filters ${className}`} aria-label={label}/>;
}
