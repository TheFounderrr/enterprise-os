import { cloneElement, useId, type ComponentPropsWithRef, type ReactElement } from "react";
import { LoaderCircle } from "lucide-react";

export type Tone = "neutral" | "info" | "success" | "warning" | "error" | "accent";
type ButtonProps = ComponentPropsWithRef<"button"> & {
  variant?: "primary" | "secondary" | "ghost" | "outline" | "destructive" | "link";
  size?: "sm" | "md" | "lg";
  loading?: boolean;
};

export function Button({variant = "primary", size = "md", loading = false, type = "button",
  children, disabled, className = "", ...props}: ButtonProps) {
  return <button {...props} type={type} className={`eos-button ${className}`}
    data-variant={variant} data-size={size} aria-busy={loading || undefined} disabled={disabled || loading}>
    {loading && <LoaderCircle aria-hidden className="eos-spinner" size={16}/>}
    {children}
  </button>;
}

export function IconButton({label, children, className = "", variant = "secondary", ...props}:
  Omit<ButtonProps, "aria-label" | "children"> & {label: string; children: ReactElement}) {
  return <Button {...props} variant={variant} className={`eos-icon ${className}`} aria-label={label}>
    {!props.loading && <span aria-hidden>{children}</span>}
  </Button>;
}

type InputProps = ComponentPropsWithRef<"input">;

export function Input({className = "", ...props}: InputProps) {
  return <input {...props} className={`eos-input ${className}`}/>;
}

export function FormField({label, hint, error, children}: {
  label: string; hint?: string; error?: string;
  children: ReactElement<Pick<InputProps, "id" | "aria-describedby" | "aria-invalid">>;
}) {
  const generated = useId();
  const id = children.props.id ?? generated;
  const description = [children.props["aria-describedby"], hint && id + "-hint", error && id + "-error"]
    .filter(Boolean).join(" ");
  return <div className="eos-field">
    <label htmlFor={id}>{label}</label>
    {cloneElement(children, {
      id, "aria-describedby": description || undefined,
      "aria-invalid": error ? true : children.props["aria-invalid"],
    })}
    {hint && <small id={id + "-hint"}>{hint}</small>}
    {error && <small role="alert" id={id + "-error"}>{error}</small>}
  </div>;
}

export function Badge({tone = "neutral", className = "", ...props}: ComponentPropsWithRef<"span"> & {tone?: Tone}) {
  return <span {...props} className={`eos-badge ${className}`} data-tone={tone}/>;
}

export function Card({raised = false, className = "", ...props}:
  ComponentPropsWithRef<"div"> & {raised?: boolean}) {
  return <div {...props} className={`eos-card ${className}`} data-raised={raised || undefined}/>;
}

export function Skeleton({shape = "line", label, className = ""}: {
  shape?: "line" | "avatar" | "block"; label?: string; className?: string;
}) {
  return <div className={`eos-skeleton ${className}`} data-shape={shape}
    role={label ? "status" : undefined} aria-label={label} aria-hidden={!label || undefined}/>;
}
