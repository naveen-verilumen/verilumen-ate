"use client";

import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight, RefreshCw, Upload } from "lucide-react";
import type { AgentEmbedKey } from "@/lib/agentEmbedUrls";
import { suiteTools, toolKeys } from "@/lib/suiteTools";
import { setComparison } from "@/lib/copilot";

type Source = { id: string; kind: string; label: string; lot_id: string | null; wafer_id: string | null };
type Pair = { slots: number; baseline_ms: number; optimized_ms: number; saved_ms: number; saved_pct: number | null };
type Report = {
  choices: Source[]; selected: Source | null; totals: Pair | null;
  blocks: (Pair & { block: string; agent: AgentEmbedKey })[];
};
type Agent = { agent: AgentEmbedKey; inputs: number; outputs: number; runs: number; latest: string | null };
type Dataset = {
  id: string; name: string; sha256: string; role: string; size_bytes: number; origin: string;
  profile: { rows?: number; PASS?: number; FAIL?: number; profile_error?: string };
};
type Run = { id: string; origin: string; action: string; outputs: Record<string, string | number | boolean>;
  files: { id: string; role: string }[] };

const fmt = new Intl.NumberFormat("en-US", { maximumFractionDigits: 6 });
const duration = (n: number, seconds: boolean) => {
  const value = seconds ? n / 1000 : n;
  if (value !== 0 && Math.abs(value) < 0.001) return fmt.format(n * 1e6) + " ns";
  return value.toLocaleString("en-US", { maximumFractionDigits: 3 }) + (seconds ? " s" : " ms");
};
const card = "rounded-lg border border-[var(--line)] bg-[var(--panel)] p-4 sm:p-5";
const muted = "text-xs text-[var(--muted)]";
const selectStyle = "max-w-full rounded border border-[var(--line-bright)] bg-[var(--panel-2)] px-3 py-2 text-sm";
async function read<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch("/api/evidence/" + path, { ...init, cache: "no-store" });
  const data = await r.json();
  if (!r.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Database unavailable");
  return data;
}

function Files({ agent }: { agent: AgentEmbedKey }) {
  const [offset, setOffset] = useState(0);
  const files = useQuery({
    queryKey: ["datasets", agent, offset],
    queryFn: () => read<Dataset[]>("datasets/" + agent + "?limit=21&offset=" + offset),
    refetchInterval: 30000,
  });
  const runs = useQuery({ queryKey: ["runs", agent], queryFn: () => read<Run[]>("runs/" + agent), refetchInterval: 30000 });
  if (files.isError || runs.isError) return <p role="alert">Unable to read the stored data.</p>;
  const [selectedRun, setSelectedRun] = useState("");
  const latest = runs.data?.find(row => row.id === selectedRun) ?? runs.data?.[0];
  return <section className={card}>
    <h3 className="font-semibold">{suiteTools[agent].name}</h3>
    {runs.data && runs.data.length > 1 && <select aria-label="Saved agent result" className={selectStyle + " mt-3"}
      value={latest?.id} onChange={e => setSelectedRun(e.target.value)}>
      {runs.data.map(row => <option key={row.id} value={row.id}>{row.action} · {row.origin} · {row.id.slice(0, 10)}</option>)}
    </select>}
    {latest && <details className="my-3 text-sm">
      <summary className="cursor-pointer">Result · {latest.action} · {latest.origin} · {latest.id.slice(0, 10)}</summary>
      <div className="flex flex-wrap gap-3 py-2">{latest.files.map(f =>
        <a key={f.id + f.role} className="text-[var(--cyan)]" href={"/api/evidence/files/" + f.id} download>
          {f.role} · {f.id.slice(0, 8)}</a>)}</div>
      <pre className="max-h-64 overflow-auto text-xs">{JSON.stringify(latest.outputs, null, 2)}</pre>
    </details>}
    {files.isPending ? <p>Reading files…</p> : files.data.length === 0 ? <p>No files recorded.</p> :
      <ul>{files.data.slice(0, 20).map(f => <li key={f.id} className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--line)] py-2">
        <a className="break-all text-sm text-[var(--cyan)]" href={"/api/evidence/files/" + f.id} download={f.name}>{f.name}</a>
        <span className={muted}>{f.role} · {f.origin} · {fmt.format(f.size_bytes)} B
          {f.profile.rows != null && " · " + fmt.format(f.profile.rows) + " rows"}
          {f.profile.profile_error && " · raw file only"} · {f.sha256.slice(0, 10)}</span>
      </li>)}</ul>}
    <div className="mt-3 flex gap-3">
      {offset > 0 && <button className="suite-action" onClick={() => setOffset(offset - 20)}>Previous</button>}
      {(files.data?.length ?? 0) > 20 && <button className="suite-action" onClick={() => setOffset(offset + 20)}>Next files</button>}
    </div>
  </section>;
}

export function RecordedRuns({ onNavigate }: { onNavigate: (id: AgentEmbedKey) => void }) {
  const [id, setId] = useState("");
  const [agent, setAgent] = useState<AgentEmbedKey | null>(null);
  const [notice, setNotice] = useState("");
  const [uploading, setUploading] = useState(false);
  const report = useQuery({
    queryKey: ["timings", id],
    queryFn: () => read<Report>("tto" + (id ? "?comparison_id=" + encodeURIComponent(id) : "")),
    refetchInterval: 15000, retry: 1,
  });
  const catalog = useQuery({ queryKey: ["agent-catalog"], queryFn: () => read<Agent[]>("agents"), refetchInterval: 15000 });
  const data = report.isError ? undefined : report.data;
  const source = data?.selected;
  const t = data?.totals;
  const max = Math.max(1e-6, ...(data?.blocks ?? []).map(b => Math.max(b.baseline_ms, b.optimized_ms)));
  const ms = (value: number) => duration(value, (t?.baseline_ms ?? 0) >= 1000);
  useEffect(() => {
    setComparison(source?.id);
    return () => setComparison(undefined);
  }, [source?.id]);

  async function upload(file: File) {
    setUploading(true);
    setNotice("");
    try {
      const form = new FormData();
      form.set("file", file);
      const saved = await read<{id: string; created: boolean}>("tto", { method: "POST", body: form });
      setId(saved.id);
      setNotice(saved.created ? "Run saved." : "This run is already stored. Totals are unchanged.");
      await Promise.all([report.refetch(), catalog.refetch()]);
    } catch (e) {
      setNotice(e instanceof Error ? e.message : "Import failed.");
    } finally {
      setUploading(false);
    }
  }
  return <div className="space-y-4 text-[var(--text)]">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h1 className="text-xl font-semibold">Recorded runs</h1>
      <div className="flex max-w-full flex-wrap items-center gap-2">
        <select aria-label="Test run" className={selectStyle} value={id} onChange={e => setId(e.target.value)}>
          <option value="">Latest run · measured first</option>
          {data?.choices.map(c => <option key={c.id} value={c.id}>{c.label} · {c.kind}</option>)}
        </select>
        <button aria-label="Refresh results" className="suite-action" onClick={() => { void report.refetch(); void catalog.refetch(); }}><RefreshCw size={15} /></button>
        <label className="suite-action accent cursor-pointer"><Upload size={15} />{uploading ? "Importing…" : "Import timing CSV"}
          <input type="file" className="sr-only" accept=".csv" disabled={uploading} onChange={e => {
            const f = e.target.files?.[0]; if (f) void upload(f); e.target.value = "";
          }} />
        </label>
      </div>
    </div>
    {notice && <p role="status" className="text-sm text-[var(--amber)]">{notice}</p>}
    <section className={card}>
      {report.isError ? <p role="alert">Timing records unavailable. Check the backend and refresh.</p> :
        report.isPending ? <p>Reading timing records…</p> : !source || !t ? <p>No paired times recorded. Import a serial test run or run a Vector Memory simulation.</p> :
        <>
          <div className="flex flex-wrap items-center gap-3">
            <strong className={source.kind === "measured" ? "text-[var(--green)]" : "text-[var(--amber)]"}>{source.kind.toUpperCase()}</strong>
            <span>{[source.label, source.lot_id, source.wafer_id].filter(Boolean).join(" · ")}</span>
            <span className={muted}>{t.slots} {t.slots === 1 ? "timing pair" : "timing pairs"}</span>
          </div>
          <div className="my-5 grid grid-cols-2 gap-4 sm:grid-cols-4">
            {[["Baseline", ms(t.baseline_ms)], ["Optimized", ms(t.optimized_ms)], ["Net saving", ms(t.saved_ms)],
              ["Reduction", t.saved_pct == null ? "—" : t.saved_pct.toFixed(2) + "%"]].map(([k, v], i) =>
              <div key={k}><p className={muted}>{k}</p>
                <p className="mt-1 font-mono text-lg font-medium sm:text-xl" style={{color: i < 2 ? "var(--text)" : t.saved_ms < 0 ? "var(--red)" : "var(--green)"}}>{v}</p></div>)}
          </div>
          <div className="overflow-auto">
            <table className="w-full min-w-[640px] text-right text-sm tabular-nums">
              <thead className={muted}><tr><th className="text-left">Test block</th><th>Pairs</th><th>Baseline</th><th className="text-[var(--cyan)]">Optimized</th><th>Saved</th></tr></thead>
              <tbody>{data.blocks.map(b => <tr key={b.agent+b.block} className="border-t border-[var(--line)]">
                <td className="w-[40%] py-3 pr-4 text-left">
                  <button onClick={() => onNavigate(b.agent)}>{b.block.replace(/_/g, " ")} <span className={muted}>· {suiteTools[b.agent].name}</span></button>
                  <div className="mt-2 h-1 rounded bg-[var(--muted)]" style={{width: (100*b.baseline_ms/max)+"%"}} />
                  <div className="mt-1 h-1 rounded bg-[var(--cyan)]" style={{width: (100*b.optimized_ms/max)+"%"}} />
                </td><td>{b.slots}</td><td>{ms(b.baseline_ms)}</td><td>{ms(b.optimized_ms)}</td>
                <td style={{color:b.saved_ms < 0 ? "var(--red)" : "var(--green)"}}>{ms(b.saved_ms)}</td>
              </tr>)}</tbody>
            </table>
          </div>
        </>}
      <details className={"mt-4 " + muted}>
        <summary className="cursor-pointer">Timing CSV format and calculation</summary>
        <p className="mt-2">Use a single run, lot and wafer. Give each serial block one owner per unit and attempt. Group parallel sites into one elapsed interval. Set kind to measured, estimated or demo.</p>
        <code className="block overflow-auto py-2">run_id,lot_id,wafer_id,unit_id,attempt,block,agent,baseline_ms,optimized_ms,kind</code>
        <p>Agent IDs are {toolKeys.join(", ")}. Reduction equals total saved time divided by total baseline time.</p>
      </details>
    </section>
    <section className={card}>
      <h2 className="mb-3 font-semibold">Agent data</h2>
      {agent && <Files key={agent} agent={agent} />}
      {catalog.isError ? <p role="alert">Could not read the dataset catalog.</p> :
        <div className="overflow-auto"><table className="w-full min-w-[540px] text-right text-sm tabular-nums">
          <thead className={muted}><tr><th className="text-left">View files and results</th><th>Unique inputs</th><th>Outputs</th><th>Saved results</th><th>Open</th></tr></thead>
          <tbody>{catalog.data?.map(r => <tr key={r.agent} className="border-t border-[var(--line)]">
            <td className="py-2 text-left"><button aria-pressed={agent === r.agent} className="text-[var(--cyan)]" onClick={() => setAgent(r.agent === agent ? null : r.agent)}>{suiteTools[r.agent].name}</button></td>
            <td>{r.inputs}</td><td>{r.outputs}</td><td>{r.runs}</td>
            <td><button aria-label={"Open " + suiteTools[r.agent].name} onClick={() => onNavigate(r.agent)}><ArrowUpRight size={16} /></button></td>
          </tr>)}</tbody>
        </table></div>}
    </section>

  </div>;
}
