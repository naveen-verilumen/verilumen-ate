import { useEffect, useState, type ReactNode } from "react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { VL_COLORS, VL_RECHARTS_AXIS, VL_RECHARTS_TOOLTIP } from "@verilumen/ui/chartTheme";

const TABS = ["Upload dataset", "Overview", "Settle detection", "Vectors and dies", "Delta-IDDQ", "Validation report", "Tests and hardware data"];
const SUBTESTS = [
  { name: "Enter IDDQ mode", base: 40, ms: [40, 12.1, 12.1, 3.1] },
  { name: "Vectors 1–2", base: 80, ms: [80, 28, 28, 28] },
  { name: "Coverage vectors", base: 140, ms: [140, 54, 18, 18] },
];

function useApi<T>(url: string | null) {
  const [state, set] = useState<{ data?: T; error?: string }>({});
  useEffect(() => {
    set({});
    if (!url) return;
    let live = true;
    fetch(url)
      .then(async (r) => (r.ok ? r.json() : Promise.reject(new Error((await r.json().catch(() => null))?.detail ?? `${url} returned ${r.status}`))))
      .then((data) => live && set({ data }))
      .catch((e: Error) => live && set({ error: e.message }));
    return () => { live = false; };
  }, [url]);
  return state;
}

const Card = ({ title, children }: { title: string; children: ReactNode }) => (
  <section className="vl-card p-5 flex flex-col gap-3 overflow-x-auto"><h2 className="text-sm font-bold">{title}</h2>{children}</section>
);
const Note = ({ error }: { error?: string }) => <p className="text-sm">{error ?? "Loading…"}</p>;
const Table = ({ head, rows }: { head: string[]; rows: ReactNode[][] }) => (
  <table className="w-full text-sm text-left">
    <thead><tr>{head.map((h) => <th key={h} className="py-2 pr-3">{h}</th>)}</tr></thead>
    <tbody>{rows.map((r, i) => <tr key={i} className="border-t border-[var(--line)]">{r.map((c, j) => <td key={j} className="py-2 pr-3">{c}</td>)}</tr>)}</tbody>
  </table>
);


const COLORS = ["#6bc1f2", "#6ee7a8", "#f2b155"];

function Timeline({ phase, actual }: { phase: number; actual: number[] }) {
  const bars: [string, number[]][] = [["Baseline", SUBTESTS.map((s) => s.ms[0])], [`Target, phase ${phase}`, SUBTESTS.map((s) => s.ms[phase])], [`Actual, phase ${phase}`, actual]];
  return (
    <Card title="Execution timeline: target and actual (hover a bar for its time)">
      <div className="flex gap-4 text-xs">{SUBTESTS.map((s, i) => <span key={s.name}><span className="inline-block size-2 rounded-full mr-1" style={{ background: COLORS[i] }} />{s.name}</span>)}</div>
      {bars.map(([label, values]) => (
        <div key={label} className="grid grid-cols-[130px_1fr_80px] items-center gap-3 text-sm">
          <span>{label}</span>
          <div className="flex h-7 gap-0.5 vl-surface-deep rounded">
            {SUBTESTS.map((s, i) => <div key={s.name} title={`${s.name}: ${values[i]} ms`} className="rounded text-xs font-mono flex items-center justify-center overflow-hidden whitespace-nowrap" style={{ width: `${values[i] / 2.6}%`, background: COLORS[i], color: "#05080e" }}>{values[i] >= 12 ? `${values[i]} ms` : ""}</div>)}
          </div>
          <span className="font-mono">{Math.round(values.reduce((n, v) => n + v, 0) * 10) / 10} ms</span>
        </div>
      ))}
    </Card>
  );
}

const PARAMS = [["Limit per vector", "15", "µA"], ["Delta limit", "1.0", "µA"], ["Readings per vector", "4", ""], ["Settle rule", "2 readings within 20", "nA"], ["Settle cap", "20", "ms"], ["Temperature", "25", "°C"]];

interface Compare { target_ms: number; calculated_ms: number; parts_ms: number[]; kept_pct: number; hours: number; target_hours: number; dies: number; vec_source: string; curve_source: string }

function Overview() {
  const [phase, setPhase] = useState(3);
  const c = useApi<Compare>(`./api/compare?phase=${phase}`);
  const m = c.data;
  const tenth = (v: number) => Math.round(v * 10) / 10;
  const cards = m ? [
    ["Time per die", `${m.calculated_ms} ms`, `${m.target_ms} ms`],
    ["Saved", `${tenth(260 - m.calculated_ms)} ms`, `${tenth(260 - m.target_ms)} ms`],
    ["Tester hours freed a year", `${m.hours} h`, `${m.target_hours} h`],
    ["Old fails still caught", `${m.kept_pct}%`, phase === 1 ? "100%" : "99.8%"],
  ] : [];
  return (
    <>
      <div className="flex flex-wrap gap-2">{[1, 2, 3].map((p) => <button key={p} aria-pressed={p === phase} className={p === phase ? "vl-btn-primary" : "vl-btn-secondary"} onClick={() => setPhase(p)}>Phase {p}: {["Faster measuring", "Fewer vectors", "Faster mode entry"][p - 1]}</button>)}</div>
      <p className="text-sm">{["Same 8 vectors. Stops waiting once the current settles, takes 4 readings per vector and puts all blocks into IDDQ mode together.", "Phase 1, plus the 6 coverage vectors are replaced by 2 better ones (R1, R2), checked with a delta-IDDQ limit.", "Phase 2, plus IDDQ starts straight after the ISB test, so less time is needed to enter IDDQ mode."][phase - 1]}</p>
      {!m ? <Note error={c.error} /> : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">{cards.map(([k, actual, target]) => <Card key={k} title={k}><div><div className="text-xs">Actual</div><div className="vl-kpi-value text-3xl" style={{ color: "var(--text)" }}>{actual}</div></div><div className="text-sm">Target: <span className="font-mono" style={{ color: VL_COLORS.cyan }}>{target}</span></div></Card>)}</div>
          <Timeline phase={phase} actual={m.parts_ms} />
          <p className="text-xs">Actual values are calculated from {m.curve_source === m.vec_source ? m.curve_source : `${m.curve_source} (settle curves) and ${m.vec_source} (readings)`}, {m.dies} dies. Mode-entry, load and reading times come from the guide, because the data does not contain them.</p>
    <Card title="Test settings"><Table head={["Parameter", "Value", "Unit"]} rows={PARAMS} /></Card>
        </>
      )}
    </>
  );
}

// Same rule as iddq_opt/settle.py: 2 readings within 20 nA, capped at 20 ms
function SettleTables({ points }: { points: { t_ms: number; measured_ua: number }[] }) {
  const x = points.map((p) => p.measured_ua);
  const mean = (a: number[]) => a.reduce((n, v) => n + v, 0) / a.length;
  const limit = points.findIndex((p) => p.t_ms >= 20);
  const cap = limit < 0 ? x.length - 1 : limit;
  let k = 1;
  while (k < cap && Math.abs(x[k] - x[k - 1]) > 0.02) k++;
  const after = [2, 4, 6, 8].map((i) => x[k + i]).filter((v) => v !== undefined);
  if (x.length < 10 || !after.length) return <p className="text-sm">Not enough samples for a summary.</p>;
  const final = mean(x.slice(-10));
  const reading = mean(after);
  return (
    <>
      <Card title="What this die shows">
        <Table head={["Item", "Value"]} rows={[
          ["Current at the first sample", `${x[0].toFixed(2)} µA`],
          ["Settled current (average of last 10 samples)", `${final.toFixed(2)} µA`],
          ["Waiting stops at", `${points[k].t_ms} ms${k >= cap ? " (20 ms cap reached)" : ""}`],
          ["Reading taken after stopping", `${reading.toFixed(2)} µA`],
          ["Difference from settled current", `${Math.round(Math.abs(reading - final) * 1000)} nA (target under 50 nA)`],
        ]} />
      </Card>
      <Card title="Graph data">
        <Table head={["Time (ms)", "Current (µA)"]} rows={points.filter((p) => [0.5, 1, 2, 3, 4, 5, 6, 8, 10, 15, 20, 30, 40].includes(p.t_ms)).map((p) => [p.t_ms, p.measured_ua.toFixed(3)])} />
      </Card>
    </>
  );
}

function Settle() {
  const list = useApi<string[]>("./api/settle");
  const [die, setDie] = useState("");
  const id = die || list.data?.[0];
  const curve = useApi<{ t_ms: number; measured_ua: number; range_change: boolean }[]>(id ? `./api/settle/${encodeURIComponent(id)}` : null);
  if (!list.data) return <Note error={list.error} />;
  return (
    <>
    <Card title="Current after a state load (with range change)">
      <label className="text-sm">Die <select className="vl-field p-2" value={id} onChange={(e) => setDie(e.target.value)}>{list.data.map((d) => <option key={d}>{d}</option>)}</select></label>
      {curve.data ? (
        <ResponsiveContainer width="100%" height={320}>
          <LineChart data={(curve.data.some((p) => p.range_change) ? curve.data.filter((p) => p.range_change) : curve.data)}>
            <CartesianGrid stroke="#1a2433" />
            <XAxis dataKey="t_ms" {...VL_RECHARTS_AXIS} unit=" ms" />
            <YAxis {...VL_RECHARTS_AXIS} unit=" µA" domain={["auto", "auto"]} />
            <Tooltip {...VL_RECHARTS_TOOLTIP} />
            <Line dataKey="measured_ua" stroke={VL_COLORS.cyan} dot={false} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      ) : <Note error={curve.error} />}
    </Card>
    {curve.data && <SettleTables points={curve.data.some((p) => p.range_change) ? curve.data.filter((p) => p.range_change) : curve.data} />}
    </>
  );
}

interface Die { ECID: string; delta_ua: number; new_fail: boolean; result?: string; defect_type: string }

function Dies() {
  const [q, setQ] = useState("");
  const [failed, setFailed] = useState(true);
  const [sel, setSel] = useState("");
  const dies = useApi<Die[]>(`./api/dies?q=${encodeURIComponent(q)}&failed=${failed}`);
  const vec = useApi<{ vector_id: string; iddq_ua: number; settle_ms: number }[]>(sel ? `./api/dies/${encodeURIComponent(sel)}/vectors` : null);
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="Dies (first 50)">
        <input aria-label="Search die ID" placeholder="Search die ID" className="vl-field p-2" value={q} onChange={(e) => setQ(e.target.value)} />
        <label className="text-sm"><input type="checkbox" checked={failed} onChange={(e) => setFailed(e.target.checked)} /> Failed dies only</label>
        {dies.data ? <Table head={["Die", "Delta µA", "Result", "Defect or reason"]} rows={dies.data.map((d) => [<button className="underline" onClick={() => setSel(d.ECID)}>{d.ECID}</button>, d.delta_ua, d.result ?? (d.new_fail ? "Fail" : "Pass"), d.defect_type])} /> : <Note error={dies.error} />}
      </Card>
      <Card title={sel ? `Vector readings for ${sel}` : "Select a die to see its vectors"}>
        {vec.data && <Table head={["Vector", "IDDQ µA", "Settle ms"]} rows={vec.data.map((v) => [v.vector_id, v.iddq_ua, v.settle_ms])} />}
        {vec.error && <Note error={vec.error} />}
      </Card>
    </div>
  );
}

function Delta() {
  const hist = useApi<{ ua: string; dies: number }[]>("./api/delta-histogram");
  if (!hist.data) return <Note error={hist.error} />;
  const all = hist.data.reduce((n, b) => n + b.dies, 0);
  const count = (from: number, to: number) => hist.data!.filter((b) => Number(b.ua) > from && Number(b.ua) <= to).reduce((n, b) => n + b.dies, 0);
  const share = (n: number) => `${all ? ((100 * n) / all).toFixed(1) : 0}%`;
  const groups: [string, number, string][] = [
    ["0 to 0.5 µA", count(0, 0.5), "Normal: vectors read almost the same"],
    ["0.5 to 1.0 µA", count(0.5, 1), "Pass, but closer to the limit"],
    ["Above 1.0 µA", count(1, 99), "Fail: some vectors draw extra current"],
  ];
  return (
    <>
    <Card title="Delta-IDDQ across dies (limit 1.0 µA, last bar holds 2.0 µA and above)">
      <ResponsiveContainer width="100%" height={320}>
        <BarChart data={hist.data}>
          <XAxis dataKey="ua" {...VL_RECHARTS_AXIS} />
          <YAxis {...VL_RECHARTS_AXIS} scale="sqrt" />
          <Tooltip {...VL_RECHARTS_TOOLTIP} />
          <ReferenceLine x="1.0" stroke={"#f0667a"} />
          <Bar dataKey="dies" fill={VL_COLORS.cyan} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </Card>
    <Card title={`Summary of ${all} dies (delta = highest reading minus lowest)`}>
      <Table head={["Delta range", "Dies", "Share", "Meaning"]} rows={groups.map(([r, n, m]) => [r, n, share(n), m])} />
    </Card>
    <Card title="Graph data">
      <Table head={["Bar", "Delta range (µA)", "Dies"]} rows={hist.data.map((b, i) => [b.ua, i === hist.data!.length - 1 ? "above 1.9" : `${(Number(b.ua) - 0.1).toFixed(1)} to ${b.ua}`, b.dies])} />
    </Card>
    </>
  );
}

function Validation() {
  const v = useApi<{ gates: { name: string; status: string; value: unknown }[] }>("./api/validation");
  if (!v.data) return <Note error={v.error} />;
  const label: Record<string, string> = { pass: "Pass", fail: "Fail", pending: "Pending" };
  return <Card title="Release checks"><Table head={["Check", "Status", "Value"]} rows={v.data.gates.map((g) => [g.name, label[g.status] ?? g.status, String(g.value)])} /></Card>;
}

interface UploadRow { ecid: string; result: string; reason: string; max_ua: number | null; delta_ua: number | null; vectors_used: string; readings: string }
interface UploadResult { file: string; dies: number; counts: Record<string, number>; median_max_ua: number | null; notes: string[]; rows: UploadRow[] }

function toCsv(rows: UploadRow[]) {
  const keys: (keyof UploadRow)[] = ["ecid", "result", "reason", "max_ua", "delta_ua", "vectors_used", "readings"];
  // A leading quote stops spreadsheet programs from running a cell as a formula
  const cell = (v: unknown) => {
    const text = String(v ?? "");
    return `"${(/^[=+\-@]/.test(text) ? `'${text}` : text).replace(/"/g, '""')}"`;
  };
  return [keys.join(","), ...rows.map((r) => keys.map((k) => cell(r[k])).join(","))].join("\n");
}

function Upload() {
  const [result, setResult] = useState<UploadResult>();
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");

  async function send(file?: File) {
    if (!file) return;
    setResult(undefined);
    setStatus("Reading file…");
    try {
      const r = await fetch(`./api/upload?name=${encodeURIComponent(file.name)}`, { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: file });
      const data = await r.json();
      if (!r.ok) throw new Error(typeof data.detail === "string" ? data.detail : `Upload returned ${r.status}`);
      setResult(data);
      setStatus("");
    } catch (e) {
      setStatus(`Could not use this file. ${(e as Error).message}`);
    }
  }

  function download() {
    if (!result) return;
    const url = URL.createObjectURL(new Blob([toCsv(result.rows)], { type: "text/csv" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "iddq_results.csv";
    link.click();
    URL.revokeObjectURL(url);
  }

  const shown = result?.rows.filter((r) => r.ecid.toLowerCase().includes(q.toLowerCase())).slice(0, 100) ?? [];
  return (
    <>
      <Card title="Upload your data (CSV or Excel, up to 20 MB)">
        <p className="text-sm">Columns: ecid, iddq_ua, and vector_id (one row per die and vector). Readings update Vectors and dies and Delta-IDDQ. Curve data (ecid, t_ms, measured_ua, range_change) updates Settle detection. Nothing is saved to disk.</p>
        <input aria-label="Choose data file" type="file" accept=".csv,.xlsx" className="vl-field p-2 text-sm" onChange={(e) => void send(e.target.files?.[0])} />
        {status && <p className="text-sm">{status}</p>}
      </Card>
      {result && (
        <Card title={`Results for ${result.file}`}>
          <p className="text-sm">{result.dies} dies. Fail {result.counts["Fail"]}, pass {result.counts["Pass"]}, check data {result.counts["Check data"]}, not judged {result.counts["Not judged"]}. Median reading {result.median_max_ua ?? "none"} µA.</p>
          {result.notes.map((n) => <p key={n} className="text-sm">{n}</p>)}
          <div className="flex flex-wrap gap-2">
            <input aria-label="Search die ID" placeholder="Search die ID" className="vl-field p-2" value={q} onChange={(e) => setQ(e.target.value)} />
            <button className="vl-btn-secondary" onClick={download}>Download results</button>
          </div>
          <Table head={["Die", "Result", "Reason", "Highest µA", "Delta µA", "Readings µA"]} rows={shown.map((r) => [r.ecid, r.result, r.reason, r.max_ua, r.delta_ua ?? "–", r.readings])} />
          <p className="text-xs">The table shows up to 100 matching dies.</p>
        </Card>
      )}
    </>
  );
}

function HardwareUpload({ onDone }: { onDone: () => void }) {
  const [msg, setMsg] = useState("");
  const send = async (file?: File) => {
    if (!file) return;
    setMsg("Reading the file…");
    const r = await fetch(`./api/upload?add=true&name=${encodeURIComponent(file.name)}`, { method: "POST", body: file });
    const j = await r.json().catch(() => ({}));
    setMsg(r.ok ? `Added from ${file.name}: ${j.sheets?.join(", ") || "readings"}` : `Upload failed. ${j.detail ?? r.status}`);
    if (r.ok) onDone();
  };
  return (
    <Card title="Upload hardware data (Excel or CSV)">
      <p className="text-sm">Measured tester data is added to what is already loaded. A sheet with the same name replaces the old one. Fill only the sheets you have.</p>
      <a className="underline text-sm" href="./api/template" download>Download the hardware data template (Excel)</a>
      <input aria-label="Choose hardware data file" type="file" accept=".csv,.xlsx" className="vl-field p-2" onChange={(e) => { void send(e.target.files?.[0]); e.target.value = ""; }} />
      {msg && <p className="text-sm" role="status">{msg}</p>}
    </Card>
  );
}

interface Item { id: string; name: string; status: string; result: string; need: string; source: string }

function AllTests() {
  const [n, setN] = useState(0);
  const t = useApi<{ file: string | null; items: Item[] }>(`./api/tests?n=${n}`);
  const colour: Record<string, string> = { Pass: "#6ee7a8", Fail: "#f0667a", "No data": "#f2b155" };
  const table = (title: string, start: string) => (
    <Card title={title}>
      <Table head={["ID", "Name", "Status", "Result", "From", "Sheet needed"]} rows={t.data!.items.filter((i) => i.id.startsWith(start)).map((i) => [i.id, i.name, <span style={{ color: colour[i.status] }}>{i.status}</span>, i.result, i.source, i.need])} />
    </Card>
  );
  return (
    <>
      <HardwareUpload onDone={() => setN(n + 1)} />
      {!t.data ? <Note error={t.error} /> : <>{table("Required sub-tests", "I")}{table("Proposed techniques", "T")}{table("Release check", "A")}</>}
    </>
  );
}

function UploadPage() {
  const [n, setN] = useState(0);
  return (<><Upload key={n} /><HardwareUpload onDone={() => setN(n + 1)} /></>);
}

export default function App() {
  const [tab, setTab] = useState(0);
  const View = [UploadPage, Overview, Settle, Dies, Delta, Validation, AllTests][tab];
  const [reset, setReset] = useState(0);
  const [src, setSrc] = useState<{ file: string | null; vectors: boolean; curves: boolean; demo?: boolean }>();
  useEffect(() => {
    void fetch("./api/source").then((r) => r.json()).then(setSrc);
  }, [tab, reset]);
  return (
    <div className="flex flex-col md:flex-row min-h-screen">
      <aside className="md:w-60 shrink-0 p-4 flex flex-col gap-1 border-r border-[var(--line)] bg-[var(--panel)]">
        <h1 className="text-base font-bold mb-3" style={{ color: VL_COLORS.cyan }}>IDDQ Optimizer</h1>
        <nav aria-label="Views" className="flex flex-col gap-1">{TABS.map((t, i) => <button key={t} aria-current={i === tab ? "page" : undefined} className="text-left text-sm rounded px-3 py-2 min-h-11" style={i === tab ? { background: "rgba(107,193,242,.12)", color: VL_COLORS.cyan } : undefined} onClick={() => setTab(i)}>{i + 1}&nbsp; {t}</button>)}</nav>
        <p className="text-xs mt-3 opacity-70">Demo data is shown until you upload a file. PMIC-7A, WS1, block B03.</p>
        {src?.file && <button className="vl-btn-secondary" onClick={() => void fetch("./api/upload", { method: "DELETE" }).then(() => setReset(reset + 1))}>Clear uploaded data</button>}
      </aside>
      <main className="flex-1 min-w-0 p-4 sm:p-6 flex flex-col gap-4">
        <h2 className="text-xl font-bold">{TABS[tab]}</h2>
        {tab > 0 && <p className="text-sm">Data: {src?.demo ? "demo data (synthetic). Upload your file to replace it" : src?.file ? `your file ${src.file}` : "nothing uploaded yet"}</p>}
        <View key={reset} />
      </main>
    </div>
  );
}
