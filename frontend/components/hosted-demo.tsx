"use client";

import { createContext, useContext, type ReactNode } from "react";

// Presentation only. The API independently enforces deployment and role restrictions.
// A locally seeded company can also have company.demo=true.
const HostedDemo = createContext(false);

export function HostedDemoProvider({ enabled, children }: { enabled: boolean; children: ReactNode }) {
  return <HostedDemo.Provider value={enabled}>{children}</HostedDemo.Provider>;
}

export function useHostedDemo() {
  return useContext(HostedDemo);
}

export const demoMailNotice = "В демоверсии письма получают только разрешённые адреса. На учебные адреса письма не приходят.";
