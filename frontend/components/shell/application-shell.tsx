"use client";

import { useHostedDemo } from "../hosted-demo";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  Bell, Building2, CircleUserRound, LogOut, Menu, PanelLeftClose, PanelLeftOpen, Plus, Search,
} from "lucide-react";
import { dateText, labels, type Note, type User } from "../data";
import { Button, IconButton } from "../foundation";
import { Avatar, initials } from "../library/display";
import { Breadcrumbs } from "../library/navigation";
import { Drawer, DropdownMenu, Popover, Tooltip, type TooltipLinkProps } from "../library/overlays";
import { ThemeSwitch } from "../theme";
import { creationActions, destinations, sidebarDestinations, workspacePath, type Destination } from "./navigation";
import { NavigationSearch } from "./navigation-search";

type Props = {
  user: User;
  notes: Note[];
  pending: number;
  create: (kind: string) => void;
  markRead: (id: number) => void;
  logout: () => void;
  children: ReactNode;
};

const preference = "enterprise-sidebar";

// The shell mounts only after the client session has loaded.
function useSidebar() {
  const [compact, setCompact] = useState(() => typeof window !== "undefined" && window.matchMedia("(max-width: 1199px)").matches);
  const [saved, setSaved] = useState(() => {
    try { return window.localStorage.getItem(preference); } catch { return null; }
  });
  useEffect(() => {
    const media = window.matchMedia("(max-width: 1199px)");
    const resize = () => setCompact(media.matches);
    media.addEventListener("change", resize);
    return () => media.removeEventListener("change", resize);
  }, []);
  const collapsed = saved === "rail" || (saved !== "full" && compact);
  function toggle() {
    const value = collapsed ? "full" : "rail";
    setSaved(value);
    try { window.localStorage.setItem(preference, value); } catch { /* In-memory preference only. */ }
  }
  return { collapsed, toggle };
}

function Sidebar({ items, current, collapsed, pending, user, close }: {
  items: Destination[]; current?: Destination; collapsed: boolean; pending: number; user: User; close?: () => void;
}) {
  const links = sidebarDestinations(items, user.role);
  return <>
    {!close && <Link className="shell-brand" href={workspacePath} prefetch={false} aria-label="Enterprise OS">
      <span className="brand-mark" aria-hidden/>{!collapsed && "Enterprise OS"}
    </Link>}
    <nav aria-label="Разделы" className="shell-links">
      {Array.from(new Set(links.map(item => item.group))).map(group =>
        <div key={group} className="shell-group">
          {!collapsed && <div className="shell-label">{group}</div>}
          {links.filter(item => item.group === group).map(item => {
            const { href, label, icon: Icon } = item;
            const count = href === "/requests" ? pending : 0;
            const link = (props?: TooltipLinkProps) => <Link {...props} key={href} href={href} prefetch={false}
              aria-current={current === item ? "page" : undefined} onClick={close}>
              <Icon size={18} aria-hidden/><span className={collapsed ? "eos-sr" : undefined}>{label} </span>
              {count > 0 && <small> {count}<span className="eos-sr"> в ожидании</span></small>}
            </Link>;
            return collapsed ? <Tooltip key={href} label={label} text={count ? label + " · " + count : label}
              renderLink={link}/> : link();
          })}
        </div>)}
    </nav>
    <div className="shell-company" title={user.company}>
      <span className="shell-company-mark" aria-hidden><Building2 size={19}/></span>
      <div className={collapsed ? "sr-only" : undefined}>
        <strong>{user.company}</strong><small>{user.demo ? "Демо-пространство" : "Рабочее пространство"}</small>
      </div>
    </div>
  </>;
}

function Notifications({ notes, markRead }: Pick<Props, "notes" | "markRead">) {
  const count = notes.filter(note => !note.read).length;
  return <Popover className="shell-bell" panelClassName="shell-notes" iconOnly
    label={count ? "Уведомления, новых: " + count : "Уведомления"}
    icon={<><Bell size={18} aria-hidden/>{count > 0 && <i/>}</>}>
    <h2>Уведомления</h2>
    {notes.length ? notes.map(note =>
      <button type="button" key={note.id} disabled={note.read} onClick={() => markRead(note.id)}>
        {note.message}<small>{dateText(note.created_at)}{!note.read && " · Отметить прочитанным"}</small>
      </button>) : <p>Нет уведомлений</p>}
  </Popover>;
}

function Profile({ user, logout }: Pick<Props, "user" | "logout">) {
  return <Popover className="shell-avatar" panelClassName="shell-profile" iconOnly
    label={initials(user.name) + " · Меню профиля, " + user.name} icon={<Avatar name={user.name} decorative/>}>
    <div><strong>{user.name}</strong><small>{labels[user.role]}</small></div>
    <Link href="/profile" prefetch={false}><CircleUserRound size={17} aria-hidden/>Мой профиль</Link>
    <Button variant="ghost" onClick={logout}><LogOut size={17} aria-hidden/>Выйти</Button>
  </Popover>;
}

export function ApplicationShell({ user, pending, notes, markRead, logout, create, children }: Props) {
  const hostedDemo = useHostedDemo();
  const path = usePathname();
  const [section, detail] = path.split("/").slice(1);
  const items = destinations(user.role);
  const current = items.find(item => item.href === "/" + section);
  const parents = path === workspacePath ? [] : items.filter(item => item.href === workspacePath);
  if (detail && current?.detail) parents.push(current);
  const title = (detail && current?.detail) || current?.label || "Страница";
  const { collapsed, toggle } = useSidebar();
  const search = useRef<HTMLButtonElement>(null);
  const shortcutLabel = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘ K" : "Ctrl K";
  const [layer, setLayer] = useState<"drawer" | "search" | null>(null);
  const close = () => setLayer(null);

  useEffect(() => {
    function shortcut(event: KeyboardEvent) {
      if (event.defaultPrevented || event.isComposing || !(event.ctrlKey || event.metaKey) || event.altKey || event.shiftKey ||
          (event.code !== "KeyK" && event.key.toLowerCase() !== "k")) return;
      event.preventDefault();
      if (event.repeat || document.querySelector("dialog[open]")) return;
      // Move focus out of an open popover so it can dismiss before the modal opens.
      if (document.activeElement?.closest(".eos-float")) search.current?.focus();
      setLayer("search");
    }
    const desktop = window.matchMedia("(min-width: 901px)");
    const resize = () => setLayer(value => value === "drawer" ? null : value);
    desktop.addEventListener("change", resize);
    window.addEventListener("keydown", shortcut);
    return () => {
      desktop.removeEventListener("change", resize);
      window.removeEventListener("keydown", shortcut);
    };
  }, []);

  const sidebar = { items, current, pending, user };
  return <div className="shell" data-collapsed={collapsed}>
    <a href="#workspace" className="shell-skip">К содержимому</a>
    <aside className="shell-side"><Sidebar {...sidebar} collapsed={collapsed}/></aside>
    <header className="shell-header" data-detail={parents.length > 1 || undefined}>
      <IconButton className="shell-toggle" variant="ghost" label={collapsed ? "Развернуть панель" : "Свернуть панель"}
        aria-expanded={!collapsed} onClick={toggle}>
        {collapsed ? <PanelLeftOpen size={18}/> : <PanelLeftClose size={18}/>}
      </IconButton>
      <IconButton className="shell-menu" variant="ghost" label="Меню" aria-haspopup="dialog"
        aria-expanded={layer === "drawer"} onClick={() => setLayer("drawer")}><Menu size={20}/></IconButton>
      <Breadcrumbs items={parents} current={title}
        renderLink={item => <Link href={item.href} prefetch={false}>{item.label}</Link>}/>
      <Button ref={search} variant="ghost" className="shell-find" aria-haspopup="dialog"
        aria-keyshortcuts="Control+k Meta+k" onClick={() => setLayer("search")}>
        <Search size={17} aria-hidden/><span className="eos-sr">Поиск разделов </span>
        <kbd>{shortcutLabel}</kbd>
      </Button>
      <DropdownMenu className="shell-create" label="Создать" iconOnly
        icon={<><Plus size={17} aria-hidden/><span>Создать</span></>} items={creationActions(user.role, hostedDemo, create)}/>
      <Notifications notes={notes} markRead={markRead}/>
      <ThemeSwitch className="shell-theme"/>
      <Profile user={user} logout={logout}/>
    </header>
    <main className="shell-content" id="workspace" tabIndex={-1}>{children}</main>
    {layer === "drawer" && <Drawer className="shell-drawer" title="Enterprise OS" onDismiss={close}>
      <Sidebar {...sidebar} collapsed={false} close={close}/>
    </Drawer>}
    {layer === "search" && <NavigationSearch items={items} close={close}/>}
  </div>;
}
