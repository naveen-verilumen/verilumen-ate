import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { validatePins } from "../api";
import { chart } from "../chartTheme";
import { useStore } from "../store";
import { Badge, Err, Metric, Panel, Table, btnCls, sevKind } from "../ui";

export default function PinList() {
  const { s, set } = useStore();
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const v = s.pin;
  async function onFile(f: File | undefined) {
    if (!f) return;
    setBusy(true); setErr(null);
    try { set({ pin: await validatePins(f), result: null, job: null }); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }
  const types = v?.summary ? Object.entries(v.summary.by_type).map(([name, pins]) => ({ name, pins })) : [];
  return (
    <>
      <Panel title="Pin-list upload" right={<Badge kind={v ? "cyan" : "warn"}>{v ? "source: live" : "source: demo"}</Badge>}>
        <Err msg={err} />
        <div className="flex flex-wrap items-center gap-3">
          <input aria-label="Pin list file" type="file" accept=".xlsx,.csv" disabled={busy} onChange={(e) => onFile(e.target.files?.[0])} className="text-sm" />
          <button className={btnCls} onClick={() => set({ pin: null, result: null, job: null })}>Reset to demo pin list</button>
          {busy && <span className="text-sm text-slate-400">Checking…</span>}
        </div>
        <p className="mt-2 text-xs text-slate-400">Excel (sheet Pins, optional Rails) or CSV, max 5 MB. {v ? `Rails: ${v.rails_source}.` : "Using the built-in demo pin list and rails."}</p>
      </Panel>
      {v?.summary && (
        <>
          <div className="mb-4 grid gap-3 grid-cols-2 md:grid-cols-4">
            <Metric label="Total pins" value={v.summary.total} /><Metric label="Differential pairs" value={v.summary.diff_pairs} />
            <Metric label="Max data rate (Mbps)" value={v.summary.max_rate_mbps} /><Metric label="Errors" value={v.errors} />
          </div>
          <Panel title="Pins by type">
            <div style={{ height: 220 }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={types}><CartesianGrid stroke={chart.grid} /><XAxis dataKey="name" stroke={chart.axis} fontSize={11} /><YAxis stroke={chart.axis} fontSize={11} />
                  <Tooltip contentStyle={{ background: chart.tooltipBg, border: `1px solid ${chart.grid}` }} /><Bar dataKey="pins" fill={chart.bar} /></BarChart>
              </ResponsiveContainer>
            </div>
          </Panel>
        </>
      )}
      {v && (
        <Panel title="Missing information / invalid entries">
          {v.issues.length === 0 ? <div className="text-sm text-pass">No issues</div> : (
            <table className="w-full text-left text-xs"><thead className="text-slate-400"><tr><th className="px-2 py-1">level</th><th className="px-2 py-1">pin</th><th className="px-2 py-1">issue</th></tr></thead>
              <tbody>{v.issues.map((i, k) => <tr key={k} className="border-t border-line"><td className="px-2 py-1"><Badge kind={sevKind(i.level)}>{i.level}</Badge></td><td className="px-2 py-1">{i.pin}</td><td className="px-2 py-1">{i.issue}</td></tr>)}</tbody></table>
          )}
        </Panel>
      )}
      {v?.summary && <Panel title="Pins by group"><Table rows={[v.summary.by_group]} /></Panel>}
    </>
  );
}
