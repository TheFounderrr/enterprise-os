"use client";

import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState,
  type ReactNode, type KeyboardEvent } from "react";
import { CircleHelp, X } from "lucide-react";
import { Button, IconButton } from "../foundation";

type SurfaceProps = {
  title: string;
  closeLabel?: string;
  className?: string;
  description?: string;
  onDismiss: () => void;
  children: ReactNode;
};

function ModalSurface({ title, closeLabel = "Закрыть", description, onDismiss, children, className, drawer, confirm }: SurfaceProps & {
  drawer?: boolean; confirm?: boolean;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const id = useId();
  useLayoutEffect(() => {
    const element = dialog.current!;
    const previous = document.activeElement;
    // The native top layer makes siblings inert and restores focus on close.
    element.showModal();
    if (confirm) element.querySelector<HTMLButtonElement>("[data-cancel]")?.focus();
    return () => {
      element.close();
      if (document.activeElement === document.body && previous instanceof HTMLElement && previous.isConnected) {
        previous.focus({ preventScroll: true });
      }
    };
  }, [confirm]);
  return <dialog ref={dialog} aria-labelledby={id} aria-describedby={description ? id + "-text" : undefined}
    role={confirm ? "alertdialog" : undefined} className={className ? "eos-dialog " + className : "eos-dialog"} data-drawer={drawer || undefined}
    onCancel={event => { event.preventDefault(); onDismiss(); }}>
    <div className="eos-heading">
      <h2 id={id}>{title}</h2>
      <IconButton label={closeLabel} variant="ghost" onClick={onDismiss}><X size={18}/></IconButton>
    </div>
    {description && <p id={id + "-text"}>{description}</p>}
    {children}
  </dialog>;
}

export function Dialog(props: SurfaceProps) {
  return <ModalSurface {...props} />;
}

export function Drawer(props: SurfaceProps) {
  return <ModalSurface {...props} drawer />;
}

export function ConfirmationDialog({ title, description, confirmLabel, onConfirm, onDismiss, busy, error, destructive = false }: {
  title: string; description: string; confirmLabel: string; onConfirm: () => void;
  onDismiss: () => void; busy?: boolean; error?: string; destructive?: boolean;
}) {
  return <ModalSurface title={title} description={description} onDismiss={onDismiss} confirm>
    {error && <p role="alert">{error}</p>}
    <div className="eos-actions">
      <Button data-cancel variant="secondary" onClick={onDismiss}>Отмена</Button>
      <Button variant={destructive ? "destructive" : "primary"} loading={busy} onClick={onConfirm}>{confirmLabel}</Button>
    </div>
  </ModalSurface>;
}

type Trigger = {
  label: string;
  icon?: ReactNode;
  disabled?: boolean;
  iconOnly?: boolean;
  className?: string;
  panelClassName?: string;
};

function useAnchor<T extends HTMLElement = HTMLButtonElement>(beside = false) {
  const trigger = useRef<T>(null);
  const panel = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [native, setNative] = useState(false);
  // Match the server markup until hydration. Older browsers use a fixed, hidden layer.
  useLayoutEffect(() => {
    setNative(typeof HTMLElement.prototype.showPopover === "function" &&
      typeof HTMLElement.prototype.hidePopover === "function" &&
      "popoverTargetElement" in HTMLButtonElement.prototype);
  }, []);
  const id = useId();

  useLayoutEffect(() => {
    if (!open) return;
    const anchor = trigger.current!;
    const layer = panel.current!;
    const position = () => {
      const rect = anchor.getBoundingClientRect();
      const edge = 12;
      if (beside) {
        layer.style.left = Math.min(rect.right + 10, window.innerWidth - layer.offsetWidth - edge) + "px";
        layer.style.top = Math.max(edge, Math.min(rect.top, window.innerHeight - layer.offsetHeight - edge)) + "px";
        return;
      }
      const space = window.innerHeight - rect.bottom - edge;
      const above = space < layer.scrollHeight && rect.top > space;
      const height = Math.max(0, (above ? rect.top - edge : space) - 4);
      layer.style.maxHeight = height + "px";
      layer.style.left = Math.max(edge, Math.min(rect.left, window.innerWidth - layer.offsetWidth - edge)) + "px";
      layer.style.top = (above ? rect.top - layer.offsetHeight - 4 : rect.bottom + 4) + "px";
    };
    const observer = new ResizeObserver(position);
    observer.observe(layer);
    observer.observe(anchor);
    position();
    window.addEventListener("scroll", position, true);
    window.addEventListener("resize", position);
    return () => {
      observer.disconnect();
      window.removeEventListener("scroll", position, true);
      window.removeEventListener("resize", position);
    };
  }, [open, beside]);

  const hide = useCallback(() => {
    if (native) panel.current?.hidePopover();
    setOpen(false);
  }, [native]);

  function show() {
    if (native) panel.current?.showPopover();
    setOpen(true);
  }

  function dismiss() {
    hide();
    trigger.current?.focus();
  }

  return { id, trigger, panel, open, setOpen, native, show, hide, dismiss };
}

type MenuItem = { label: string; onSelect: () => void; disabled?: boolean };

function Popup(props: Trigger & ({ items: readonly MenuItem[] } | { children: ReactNode })) {
  const { id, trigger, panel, open, setOpen, native, show, hide, dismiss } = useAnchor();
  const items = "items" in props ? props.items : null;
  const disabled = props.disabled || (items ? !items.some(i => !i.disabled) : false);
  const fromEnd = useRef(false);
  const options = useCallback(() =>
    Array.from(panel.current!.querySelectorAll<HTMLButtonElement>('[role="menuitem"]:enabled')), [panel]);

  useLayoutEffect(() => {
    if (!open) return;
    const buttons = options();
    const target = buttons[fromEnd.current ? buttons.length - 1 : 0];
    fromEnd.current = false;
    (target ?? panel.current)?.focus({ preventScroll: true });
  }, [open, options, panel]);

  useEffect(() => {
    if (!open) return;
    if (disabled) return hide();
    if (native) return;
    function outside(event: PointerEvent) {
      const path = event.composedPath();
      if (!path.includes(panel.current!) && !path.includes(trigger.current!)) hide();
    }
    document.addEventListener("pointerdown", outside, true);
    return () => document.removeEventListener("pointerdown", outside, true);
  }, [open, disabled, native, hide, panel, trigger]);

  function navigate(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      dismiss();
      return;
    }
    if (!items) return;
    if (event.key === "Tab") {
      // Let the browser advance from the trigger in the normal tab order.
      dismiss();
      return;
    }
    const buttons = options();
    const index = buttons.findIndex(node => node === document.activeElement);
    const total = buttons.length;
    let target: HTMLButtonElement | undefined;
    switch (event.key) {
      case "ArrowDown": target = buttons[(index + 1) % total]; break;
      case "ArrowUp": target = buttons[(index + total - 1) % total]; break;
      case "Home": target = buttons[0]; break;
      case "End": target = buttons[total - 1]; break;
      default:
        if (event.key.length !== 1 || event.key === " " || event.ctrlKey || event.altKey || event.metaKey) return;
        target = [...buttons.slice(index + 1), ...buttons.slice(0, index + 1)].find(node =>
          node.textContent?.toLocaleLowerCase().startsWith(event.key.toLocaleLowerCase()));
    }
    if (target) {
      event.preventDefault();
      target.focus();
    }
  }

  return <>
    <Button variant="outline" ref={trigger} disabled={disabled} className={props.className}
      aria-label={props.iconOnly ? props.label : undefined}
      popoverTarget={native ? id : undefined}
      onClick={native ? undefined : open ? hide : show}
      aria-controls={id} aria-expanded={open} aria-haspopup={items ? "menu" : "dialog"}
      onKeyDown={event => {
        if (!items || !["ArrowDown", "ArrowUp"].includes(event.key)) return;
        event.preventDefault();
        fromEnd.current = event.key === "ArrowUp";
        show();
      }}>
      {props.icon}{!props.iconOnly && props.label}
    </Button>
    <div popover={native ? "auto" : undefined} hidden={native ? undefined : !open} id={id} ref={panel} role={items ? "menu" : "dialog"}
      className={props.panelClassName ? "eos-float " + props.panelClassName : "eos-float"} aria-label={props.label} tabIndex={-1} onKeyDown={navigate}
      onBlur={event => {
        const next = event.relatedTarget;
        if (next && next !== trigger.current && !event.currentTarget.contains(next)) hide();
      }}
      onToggle={native ? event => setOpen(event.currentTarget.matches(":popover-open")) : undefined}>
      {"items" in props ? open && props.items.map(item =>
        <button type="button" key={item.label} role="menuitem" tabIndex={-1} disabled={item.disabled}
          onClick={() => { dismiss(); item.onSelect(); }}>{item.label}</button>
      ) : props.children}
    </div>
  </>;
}

export function DropdownMenu(props: Trigger & { items: readonly MenuItem[] }) {
  return <Popup {...props} />;
}

export function Popover(props: Trigger & { children: ReactNode }) {
  return <Popup {...props} />;
}

export type TooltipLinkProps = {
  ref: (node: HTMLAnchorElement | null) => void;
  "aria-describedby": string;
  onFocus: () => void;
  onBlur: () => void;
};

export function Tooltip({ label, text, renderLink }: {
  label: string; text: string; renderLink?: (props: TooltipLinkProps) => ReactNode;
}) {
  const { id, trigger, panel, open, native, show: showPanel, hide: hidePanel } = useAnchor<HTMLButtonElement | HTMLAnchorElement>(!!renderLink);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  function show() {
    clearTimeout(timer.current);
    showPanel();
  }
  const hide = useCallback(() => {
    clearTimeout(timer.current);
    hidePanel();
  }, [hidePanel]);
  useEffect(() => {
    const escape = (event: globalThis.KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        hide();
      }
    };
    if (open) document.addEventListener("keydown", escape);
    return () => {
      clearTimeout(timer.current);
      document.removeEventListener("keydown", escape);
    };
  }, [open, hide]);
  return <span className="eos-help" onMouseEnter={show} onMouseLeave={() => {
    if (document.activeElement !== trigger.current) timer.current = setTimeout(hide, 150);
  }}>
    {renderLink ? renderLink({
      ref: node => { trigger.current = node; }, "aria-describedby": id, onFocus: show, onBlur: hide,
    }) : <IconButton ref={node => { trigger.current = node; }} label={label} aria-describedby={id} size="sm" variant="ghost"
      onFocus={show} onBlur={hide} onClick={show}><CircleHelp size={16}/></IconButton>}
    <div ref={panel} id={id} popover={native ? "manual" : undefined} hidden={native ? undefined : !open} className="eos-float" role="tooltip">{text}</div>
  </span>;
}
