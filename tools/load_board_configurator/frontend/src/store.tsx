import { createContext, useContext, useState, type ReactNode } from "react";
import type { Analysis, Defaults, Job, Validate } from "./api";

export interface Project { device: string; target: number; scenario: "target" | "installed"; strategy?: "capacity_first" | "site_affinity"; totalSlots: number | null; utility: number | null;
  catalogProfile: string; cardStrategy: string; gangRank: string }
export interface Store {
  defaults: Defaults | null; project: Project; pin: Validate | null; edits: Record<string, Record<string, number>>;
  inventory: Record<string, number>; result: Analysis | null; job: Job | null; recent: Validate[];
}
const init: Store = {
  defaults: null, project: { device: "DEMO-SOC-A", target: 8, scenario: "target", totalSlots: null, utility: null, catalogProfile: "default", cardStrategy: "cheapest_first", gangRank: "legacy" },
  pin: null, edits: {}, inventory: {}, result: null, job: null, recent: [],
};
const Ctx = createContext<{ s: Store; set: (p: Partial<Store>) => void } | null>(null);

export function StoreProvider({ children }: { children: ReactNode }) {
  const [s, setS] = useState<Store>(init);
  return <Ctx.Provider value={{ s, set: (p) => setS((o) => ({ ...o, ...p })) }}>{children}</Ctx.Provider>;
}
export function useStore() {
  const c = useContext(Ctx);
  if (!c) throw new Error("StoreProvider missing");
  return c;
}
