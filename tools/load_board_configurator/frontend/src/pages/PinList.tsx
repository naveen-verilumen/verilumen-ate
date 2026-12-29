import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { getSamples, loadSample, remapPins, setRails, validatePins, type Row, type Sample, type Validate } from "../api";
import { chart } from "../chartTheme";
import { useStore } from "../store";
import { Badge, Err, Metric, Panel, Table, btnCls, inputCls, sevKind } from "../ui";
import { Mapping, Rails } from "./PinSetup";

const DEMO = "DEMO-SOC-A";
const PAGE = 100;
const ACCEPT = ".xlsx,.csv,.tsv,.txt,.json";

function count(rows: Row[], label: (r: Row) => string) {
  const m = new Map<string, number>();
  for (const r of rows) m.set(label(r), (m.get(label(r)) ?? 0) + 1);
  return [...m].map(([name, pins]) => ({ name, pins }));
}
const rateBin = (r: Row) => {
  const v = r.Data_Rate_Mbps;
  if (typeof v !== "number") return "not given";
  return v <= 0 ? "0 (analog)" : v <= 200 ? "1-200" : v <= 1600 ? "201-1600" : v <= 8000 ? "1601-8000" : v <= 16000 ? "8001-16000" : "> 16000";
};
const RATE_ORDER = ["not given", "0 (analog)", "1-200", "201-1600", "1601-8000", "8001-16000", "> 16000"];

function Chart({ title, data }: { title: string; data: { name: string; pins: number }[] }) {
  return (
    <Panel title={title}>
      <div style={{ height: 220 }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data}><CartesianGrid stroke={chart.grid} /><XAxis dataKey="name" stroke={chart.axis} fontSize={11} /><YAxis stroke={chart.axis} fontSize={11} allowDecimals={false} />
            <Tooltip contentStyle={{ background: chart.tooltipBg, border: `1px solid ${chart.grid}` }} /><Bar dataKey="pins" fill={chart.bar} /></BarChart>
        </ResponsiveContainer>
      </div>
    </Panel>
  );
}

function Preview({ rows }: { rows: Row[] }) {
  const [q, setQ] = useState("");
  const [page, setPage] = useState(0);
  const hit = q ? rows.filter((r) => Object.values(r).some((v) => String(v ?? "").toLowerCase().includes(q.toLowerCase()))) : rows;
  const pages = Math.max(1, Math.ceil(hit.length / PAGE));
  const at = Math.min(page, pages - 1);
  return (
    <Panel title="Pins as they were read" right={<span className="text-xs text-slate-400">{hit.length} of {rows.length} pins</span>}>
      <input aria-label="Search pins" className={inputCls + " mb-2"} placeholder="Search name, type, group…" value={q} onChange={(e) => { setQ(e.target.value); setPage(0); }} />
      <Table rows={hit.slice(at * PAGE, (at + 1) * PAGE)} height={360} />
      <div className="mt-2 flex items-center gap-2 text-xs">
        <button className={btnCls} disabled={at === 0} onClick={() => setPage(at - 1)}>Previous</button>
        <span>Page {at + 1} of {pages}</span>
        <button className={btnCls} disabled={at >= pages - 1} onClick={() => setPage(at + 1)}>Next</button>
      </div>
    </Panel>
  );
}

export default function PinList() {
  const { s, set } = useStore();
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [library, setLibrary] = useState<Sample[]>([]);
  const [demo, setDemo] = useState<Validate | null>(null);
  const v = s.pin ?? demo;

  useEffect(() => {
    getSamples().then((x) => {
      if (!Array.isArray(x)) return;
      setLibrary(x);
      if (x.length) loadSample(x[0].id).then((d) => { if (d?.pinlist_id) setDemo(d); }).catch(() => {});
    }).catch(() => {});
  }, []);

  /** Make a checked list the active one for analysis. */
  function use(pin: Validate, device?: string) {
    const recent = [pin, ...s.recent.filter((r) => r.filename !== pin.filename)].slice(0, 6);
    set({ pin, recent, result: null, job: null, project: device ? { ...s.project, device } : s.project });
  }
  async function run(work: () => Promise<void>) {
    setBusy(true); setErr(null);
    try { await work(); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }
  const onFile = (f: File | undefined) => f && run(async () => {
    const pin = await validatePins(f);
    const stem = f.name.replace(/\.[^.]+$/, "").replace(/[^A-Za-z0-9 ._-]+/g, "_").slice(0, 64);
    use(pin, pin.rails_source !== "demo" && s.project.device === DEMO ? stem || "DEVICE" : undefined);
  });
  const rows = v?.preview ?? [];
  const rep = v?.report;

  return (
    <>
      <Panel title="Sample library" right={<Badge kind={s.pin ? "cyan" : "warn"}>{s.pin ? "source: live" : "source: demo"}</Badge>}>
        <div className="grid gap-3 md:grid-cols-3">
          {library.map((x) => (
            <div key={x.id} className="rounded border border-line bg-panel2 p-3">
              <div className="flex items-center justify-between gap-2"><span className="text-sm font-semibold">{x.name}</span><Badge kind={x.tag === "valid" ? "pass" : x.tag === "rejection demo" ? "fail" : "cyan"}>{x.tag}</Badge></div>
              <div className="mt-1 text-xs text-slate-400">{x.device_class}: {x.description}. {x.pins} pins, {x.provenance}.</div>
              <button className={btnCls + " mt-2"} disabled={busy} onClick={() => run(async () => use(await loadSample(x.id), x.device))}>Open {x.name}</button>
            </div>
          ))}
        </div>
      </Panel>
      <Panel title="Upload your own pin list">
        <Err msg={err} />
        <div className="rounded border border-dashed border-cyan/40 p-4" onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); onFile(e.dataTransfer.files?.[0]); }}>
          <div className="mb-2 text-sm">Drag a file here, or choose one:</div>
          <div className="flex flex-wrap items-center gap-3">
            <input aria-label="Pin list file" type="file" accept={ACCEPT} disabled={busy} onChange={(e) => { onFile(e.target.files?.[0]); e.target.value = ""; }} className="text-sm" />
            <a className={btnCls} href="/api/template.csv" download>Download template CSV</a>
            <button className={btnCls} onClick={() => set({ pin: null, recent: [], result: null, job: null, project: { ...s.project, device: DEMO } })}>Reset to demo pin list</button>
            {busy && <span className="text-sm text-slate-400">Checking…</span>}
          </div>
        </div>
        <p className="mt-2 text-xs text-slate-400">Excel, CSV, TSV, TXT or JSON, max 5 MB. In use for analysis: {s.pin ? s.pin.filename ?? "uploaded list" : "built-in demo pin list"}.</p>
        {s.recent.length > 0 && (
          <div className="mt-2 flex flex-wrap items-center gap-2 text-xs"><span className="text-slate-400">Recent this session:</span>
            {s.recent.map((r) => <button key={r.pinlist_id} className={btnCls} onClick={() => use(r)}>{r.filename ?? "list"}</button>)}
          </div>
        )}
      </Panel>
      {v && rep && <Mapping key={"m" + v.pinlist_id + rep.sheet} v={v} busy={busy} onApply={(m, sheet) => run(async () => use(await remapPins(v.pinlist_id, m, sheet)))} />}
      {v && (v.rails_source === "missing" || v.rails_source === "demo-confirmed" || v.rails_source === "user") &&
        <Rails key={"r" + v.pinlist_id} v={v} busy={busy} onSave={(r, useDemo) => run(async () => use(await setRails(v.pinlist_id, r, useDemo)))} />}
      {v?.summary && (
        <>
          <div className="mb-4 grid gap-3 grid-cols-2 md:grid-cols-5">
            <Metric label="Total pins" value={v.summary.total} /><Metric label="Differential pairs" value={v.summary.diff_pairs} />
            <Metric label="Max data rate (Mbps)" value={v.summary.max_rate_mbps} /><Metric label="Errors" value={v.errors} /><Metric label="Warnings" value={v.warnings} />
          </div>
          <div className="grid gap-x-4 md:grid-cols-2">
            <Chart title="Pins by type" data={Object.entries(v.summary.by_type).map(([name, pins]) => ({ name, pins }))} />
            <Chart title="Pins by group" data={Object.entries(v.summary.by_group).map(([name, pins]) => ({ name, pins }))} />
            {rows.length > 0 && <Chart title="Data rate (Mbps)" data={count(rows, rateBin).sort((a, b) => RATE_ORDER.indexOf(a.name) - RATE_ORDER.indexOf(b.name))} />}
            {rows.length > 0 && <Chart title="IO voltage" data={count(rows, (r) => (typeof r.Voltage_V === "number" ? `${r.Voltage_V} V` : "not given")).sort((a, b) => a.name.localeCompare(b.name))} />}
          </div>
        </>
      )}
      {v && (
        <Panel title="Missing information / invalid entries">
          {v.issues.length === 0 ? <div className="text-sm text-pass">No issues</div> : (
            <div className="overflow-auto" style={{ maxHeight: 300 }}>
              <table className="w-full text-left text-xs"><thead className="text-slate-400"><tr><th className="px-2 py-1">level</th><th className="px-2 py-1">pin</th><th className="px-2 py-1">issue</th></tr></thead>
                <tbody>{v.issues.map((i, k) => <tr key={k} className="border-t border-line"><td className="px-2 py-1"><Badge kind={sevKind(i.level)}>{i.level}</Badge></td><td className="px-2 py-1">{i.pin}</td><td className="px-2 py-1">{i.issue}</td></tr>)}</tbody></table>
            </div>
          )}
        </Panel>
      )}
      {v && rows.length > 0 && <Preview key={"p" + v.pinlist_id} rows={rows} />}
    </>
  );
}
