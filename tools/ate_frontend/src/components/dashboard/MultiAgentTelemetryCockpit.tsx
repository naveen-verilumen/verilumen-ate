"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight, Sparkles } from "lucide-react";
import type { AgentEmbedKey } from "@/lib/agentEmbedUrls";
import { suiteTools, toolKeys } from "@/lib/suiteTools";

interface MultiAgentTelemetryCockpitProps {
  onNavigate: (id: AgentEmbedKey | "test_time_window") => void;
  onInvestigate: (query: string) => void;

}

export function MultiAgentTelemetryCockpit({
  onInvestigate,
  onNavigate,

}: MultiAgentTelemetryCockpitProps) {
  const catalog = useQuery({
    queryKey: ["copilot", "agent-records"],
    queryFn: async () => {
      const res = await fetch("/api/evidence/agents", { cache: "no-store" });
      if (!res.ok) throw new Error("Agent catalog unavailable");
      return res.json() as Promise<Array<{
        agent: AgentEmbedKey; latest_id: string | null; origin: string | null; latest: string | null;
        lot_id: string | null; wafer_id: string | null; inputs: number; outputs: number; runs: number;
      }>>;
    },
    refetchInterval: 30000,
    retry: 1,
  });
  return (
    <div className="cockpit-tools space-y-2">
      <div className="flex items-center justify-between py-1">
        <h2 className="font-semibold">Saved agent results</h2>
        <button className="suite-action" onClick={() => onNavigate("test_time_window")}>Dashboard</button>
      </div>
      <p className="pb-2 text-xs text-[var(--muted)]">
        {catalog.isError ? "Database unavailable. Check the hub connection." :
          catalog.isPending ? "Reading the database…" : "Latest run per agent. Lots and wafers may differ."}
      </p>
      {toolKeys.map((id) => {
        const row = catalog.isError ? undefined : catalog.data?.find(item => item.agent === id);
        const { name, icon: Icon, query } = suiteTools[id];
        return (
          <section key={id} className="rounded-xl border border-[var(--line)] bg-[var(--panel)] p-3">
            <div className="flex items-center justify-between gap-2">
              <button className="flex items-center gap-2 text-left text-sm font-semibold hover:text-[var(--cyan)]" onClick={() => onNavigate(id)}>
                <Icon size={17} className="shrink-0 text-[var(--cyan)]" />
                {name}
                <ArrowUpRight size={14} className="shrink-0 text-[var(--muted)]" />
              </button>
              <button className="suite-action" onClick={() => onInvestigate(query)}><Sparkles size={13} /> Ask</button>
            </div>
            {row && <div className="mt-2 space-y-1 text-xs text-[var(--muted)]">
              <div className="flex justify-between gap-2 tabular-nums">
                <span>{row.inputs} inputs · {row.outputs} outputs · {row.runs} runs</span>
                <span className="font-medium text-[var(--cyan)]">{row.origin ?? "No saved run"}</span>
              </div>
              {row.latest && <div>
                <code>{row.latest_id?.slice(0, 10)}</code> · {new Date(row.latest + (/[Z+]/.test(row.latest) ? "" : "Z")).toLocaleString()}
                {row.lot_id && " · " + row.lot_id}{row.wafer_id && " · " + row.wafer_id}
              </div>}
            </div>}
          </section>
        );
      })}
    </div>
  );
}
