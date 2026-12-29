import { useState } from "react";
import { getDefaults } from "../api";
import { Err, Panel, Table, inputCls } from "../ui";
import { useStore } from "../store";

export default function Project() {
  const { s, set } = useStore();
  const p = s.project, d = s.defaults;
  const upd = (x: Partial<typeof p>) => set({ project: { ...p, ...x }, result: null, job: null });
  const [err, setErr] = useState<string | null>(null);
  const changeProfile = (profile: string) => {
    getDefaults(profile).then((defaults) => set({ defaults, edits: {}, inventory: {}, result: null, job: null, project: { ...p, catalogProfile: profile } }))
      .catch((e: Error) => setErr(e.message));
  };
  const STRATEGY_TEXT: Record<string, string> = { cheapest_first: "Cheapest first (default)", spare_first: "Spare first (use free channels before new cards)", fewest_slots: "Fewest slots" };
  const RANK_TEXT: Record<string, string> = { legacy: "Current-based (default)", cost: "Lowest cost" };
  const pkg = d?.package.find((r) => r.Parameter === "Package")?.Value;
  return (
    <>
      <Panel title="Project configuration">
        <div className="grid gap-3 md:grid-cols-2">
          <label className="text-sm">Device name<input className={inputCls} value={p.device} maxLength={64} onChange={(e) => upd({ device: e.target.value })} /></label>
          <label className="text-sm">Target site count
            <input className={inputCls} type="number" min={1} max={d?.max_sites ?? 32} value={p.target}
              onChange={(e) => upd({ target: Math.min(d?.max_sites ?? 32, Math.max(1, Math.round(Number(e.target.value) || 1))) })} /></label>
          <label className="text-sm">Tester class<input className={inputCls} readOnly value={String(d?.system.Tester_Class ?? "")} /></label>
          <label className="text-sm">Package type<input className={inputCls} readOnly value={String(pkg ?? "")} /></label>
          <label className="text-sm">Scenario
            <select aria-label="Scenario" className={inputCls} value={p.scenario} onChange={(e) => upd({ scenario: e.target.value as typeof p.scenario })}>
              <option value="target">Target (buy cards as needed, slot-limited)</option>
              <option value="installed">Installed (fixed card inventory)</option>
            </select></label>
        </div>
        <Err msg={err} />
        {d?.catalog && (
          <div className="mt-3 grid gap-3 md:grid-cols-3">
            <label className="text-sm">Card catalog profile
              <select aria-label="Card catalog profile" className={inputCls} value={p.catalogProfile} onChange={(e) => changeProfile(e.target.value)}>
                {d.catalog.profiles.map((x) => <option key={x} value={x}>{x}</option>)}
              </select></label>
            <label className="text-sm">Digital card preference
              <select aria-label="Digital card preference" className={inputCls} value={p.cardStrategy} onChange={(e) => upd({ cardStrategy: e.target.value })}>
                {(d.card_strategies ?? []).map((x) => <option key={x} value={x}>{STRATEGY_TEXT[x] ?? x}</option>)}
              </select></label>
            <label className="text-sm">DPS ganging ranking
              <select aria-label="DPS ganging ranking" className={inputCls} value={p.gangRank} onChange={(e) => upd({ gangRank: e.target.value })}>
                {(d.gang_ranks ?? []).map((x) => <option key={x} value={x}>{RANK_TEXT[x] ?? x}</option>)}
              </select></label>
          </div>
        )}
      </Panel>
      <Panel title="Board requirements (05_Board_Inputs.xlsx)"><Table rows={d?.board} /></Panel>
      <Panel title="Package"><Table rows={d?.package} /></Panel>
    </>
  );
}
