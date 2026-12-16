"use client";

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { Monitor, Moon, Sun } from "lucide-react";
import { IconButton } from "./foundation";

type Mode = "dark" | "light" | "system";
const Theme = createContext<{mode: Mode; setMode: (mode: Mode) => void} | null>(null);
const key = "enterprise-theme";
const query = "(prefers-color-scheme: light)";

function readMode(): Mode {
  try {
    const stored = localStorage.getItem(key);
    if (stored === "light" || stored === "system") return stored;
  } catch { /* Persistence may be disabled. */ }
  return "dark";
}

function apply(mode: Mode, light: boolean) {
  const root = document.documentElement;
  root.dataset.themeMode = mode;
  root.dataset.theme = mode === "system" ? (light ? "light" : "dark") : mode;
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [mode, update] = useState<Mode>("dark");
  useEffect(() => {
    const media = window.matchMedia(query);
    const sync = () => {
      const next = readMode();
      apply(next, media.matches);
      update(next);
    };
    const storage = (event: StorageEvent) => {
      if (event.key === key || event.key === null) sync();
    };
    const system = () => {
      if (document.documentElement.dataset.themeMode === "system") apply("system", media.matches);
    };
    sync();
    media.addEventListener("change", system);
    window.addEventListener("storage", storage);
    return () => {
      media.removeEventListener("change", system);
      window.removeEventListener("storage", storage);
    };
  }, []);

  function setMode(next: Mode) {
    apply(next, window.matchMedia(query).matches);
    update(next);
    try { localStorage.setItem(key, next); } catch { /* Still apply to this tab. */ }
  }

  return <Theme.Provider value={{mode, setMode}}>{children}</Theme.Provider>;
}

const modes = {
  dark: {icon: Moon, label: "Тёмная", next: "light"},
  light: {icon: Sun, label: "Светлая", next: "system"},
  system: {icon: Monitor, label: "Системная", next: "dark"},
} as const;

export function ThemeSwitch({className, english = false}: {className?: string; english?: boolean}) {
  const theme = useContext(Theme);
  if (!theme) throw new Error("ThemeSwitch requires ThemeProvider");
  const {icon: Icon, label, next} = modes[theme.mode];
  const description = english ? `Change theme. Current: ${theme.mode}. Next: ${next}.`
    : `Сменить тему. Текущая — ${label}. Следующая — ${modes[next].label}`;
  return <IconButton label={description} title={description} className={className}
    onClick={() => theme.setMode(next)}><Icon size={18} /></IconButton>;
}
