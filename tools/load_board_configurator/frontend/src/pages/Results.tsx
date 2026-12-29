import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell as RCell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { analyze, getJob, getPinmap, type AnalyzeBody, type PinmapPage, type Risk, type Row } from "../api";
import { chart } from "../chartTheme";
import { useStore, type Store } from "../store";
import { Badge, Err, Metric, Panel, Table, btnCls, statusKind } from "../ui";

export function buildBody(s: Store): AnalyzeBody {
  const b: AnalyzeBody = { device: s.project.device, target_sites: s.project.target, scenario: s.project.scenario };
  if (s.pin) b.pinlist_id = s.pin.pinlist_id;
  if (s.project.scenario === "installed") b.inventory = { ...(s.defaults?.installed_inventory ?? {}), ...s.inventory };
  if (Object.keys(s.edits).length) b.card_overrides = s.edits;
  if (s.project.totalSlots !== null) b.total_slots = s.project.totalSlots;
  if (s.project.utility !== null) b.utility_lines = s.project.utility;
  if (s.project.catalogProfile !== "default") b.catalog_profile = s.project.catalogProfile;
  if (s.project.cardStrategy !== "cheapest_first") b.card_strategy = s.project.cardStrategy;
  if (s.project.gangRank !== "legacy") b.gang_rank = s.project.gangRank;
  if (s.project.strategy) b.strategy = s.project.strategy;
  return b;
}

export function allRisks(result: { risks: Risk[] } | null, job: Store["job"]): Row[] {
  const eng = (result?.risks ?? []).map((r) => ({ Severity: r.Severity, Risk: r.Risk, Value: r.Value, Limit: r.Limit, Reason: r.Reason, Mitigation: r.Mitigation }));
  const adv = (job?.status === "done" && job.result ? job.result.risks : []).map((r) => ({ Severity: r.severity, Risk: "[advisor] " + r.risk, Value: r.detail, Limit: "-", Reason: "loadboard_advisor.py", Mitigation: r.mitigation }));
  const o: Record<string, number> = { High: 0, Medium: 1, Low: 2 };
  return [...eng, ...adv].sort((a, b) => (o[String(a.Severity)] ?? 3) - (o[String(b.Severity)] ?? 3));
}

function PinMap({ run, sites }: { run: string; sites: number }) {
  const [site, setSite] = useState(""); const [page, setPage] = useState(1);
  const [d, setD] = useState<PinmapPage | null>(null); const [err, setErr] = useState<string | null>(null);
  useEffect(() => { getPinmap(run, { site: site || undefined, page, pageSize: 50 }).then(setD).catch((e: Error) => setErr(e.message)); }, [run, site, page]);
  const last = d ? Math.max(1, Math.ceil(d.total / d.page_size)) : 1;
  return (
    <>
      <Err msg={err} />
      <div className="mb-2 flex items-center gap-3 text-sm">
        <label>Site <select aria-label="Site filter" className="rounded border border-line bg-panel2 px-1" value={site} onChange={(e) => { setSite(e.target.value); setPage(1); }}>
          <option value="">all</option>{Array.from({ length: sites }, (_, i) => <option key={i} value={`S${i + 1}`}>S{i + 1}</option>)}</select></label>
        <button className={btnCls} disabled={page <= 1} onClick={() => setPage(page - 1)}>Prev</button>
        <span>Page {page} / {last} ({d?.total ?? 0} rows)</span>
        <button className={btnCls} disabled={page >= last} onClick={() => setPage(page + 1)}>Next</button>
      </div>
      <Table rows={d?.rows} height={380} />
    </>
  );
}

const TABS = ["Pin-to-channel map", "Card allocation", "Power allocation", "Risk flags", "Advisor recommendations"] as const;

export default function Results() {
  const { s, set } = useStore();
  const [busy, setBusy] = useState(false); const [err, setErr] = useState<string | null>(null);
  const [tab, setTab] = useState<(typeof TABS)[number]>(TABS[0]);
  const r = s.result, job = s.job;
  const jobId = r?.advisor_job_id ?? null;

  useEffect(() => {                       // poll the advisor job until it finishes
    if (!jobId) return;
    let stop = false; let t: ReturnType<typeof setTimeout>;
    const tick = async () => {
      try {
        const j = await getJob(jobId);
        if (stop) return;
        set({ job: j });
        if (j.status === "queued" || j.status === "running") t = setTimeout(tick, 1000);
      } catch (e) { if (!stop) setErr((e as Error).message); }
    };
    tick();
    return () => { stop = true; clearTimeout(t); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobId]);

  async function run() {
    setBusy(true); setErr(null); set({ job: null });
    try { set({ result: await analyze(buildBody(s)) }); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }
  const util = (r?.util ?? []).filter((u) => typeof u.Utilisation === "number").map((u) => ({ name: String(u.Resource), pct: Math.round(Number(u.Utilisation) * 100) }));
  const ready = !!s.defaults;
  return (
    <>
      <Panel title="Configuration results" right={<span className="flex items-center gap-2"><select aria-label="Packing strategy" className="rounded border border-line bg-panel2 px-1 text-sm" value={s.project.strategy ?? "capacity_first"} onChange={(e) => set({ project: { ...s.project, strategy: e.target.value as "capacity_first" | "site_affinity" }, result: null, job: null })}><option value="capacity_first">Packing: capacity first (default)</option><option value="site_affinity">Packing: site affinity</option></select><button className={btnCls} disabled={busy || !ready} onClick={run}>{busy ? "Analysing… (up to ~10 s)" : "Run configurator"}</button></span>}>
        <Err msg={err} />
        {!r && <div className="text-sm text-slate-400">Press <b>Run configurator</b>.</div>}
        {r && (
          <>
            <div className="mb-3 flex items-center gap-2">Status: <Badge kind={statusKind(r.status)}>{r.status}</Badge><Badge kind="cyan">source: {r.source}</Badge>{r.cached && <Badge kind="cyan">cached</Badge>}</div>
            <div className="mb-3 grid gap-3 grid-cols-2 md:grid-cols-4">
              <Metric label="Requested sites" value={r.target_sites} /><Metric label="Max sites (resources)" value={r.max_resource_sites} />
              <Metric label="Max sites (resources + sockets)" value={r.max_sites} /><Metric label="Recommended sites" value={r.recommended} />
            </div>
            {r.rails_source === "missing" && <Err msg="Power was NOT checked: this pin list has no power rails. Enter them on the Pin-list page and run again." />}
            {r.rails_source === "demo-confirmed" && <Err msg="Power results use the DEMO rails, not rails for this device." />}
            <p className="text-sm">{r.explanation}</p>
            <p className="mt-1 text-xs text-slate-400">{r.data_note}</p>
            {r.strategy_used && <p className="mt-1 text-xs text-slate-400" data-testid="strategy-note">Packing strategy used: {r.strategy_used}{r.strategy_note ? " - " + r.strategy_note : ""}</p>}
          </>
        )}
      </Panel>
      {r && r.status === "INVALID_INPUT" && <Panel title="Pin-list errors"><Table rows={r.issues as unknown as Row[]} sev="level" /></Panel>}
      {r && r.status !== "INVALID_INPUT" && (
        <>
          <Panel title="Resource utilisation (recommended site count)">
            <div style={{ height: 240 }}><ResponsiveContainer width="100%" height="100%">
              <BarChart data={util}><CartesianGrid stroke={chart.grid} /><XAxis dataKey="name" stroke={chart.axis} fontSize={10} /><YAxis stroke={chart.axis} fontSize={11} unit="%" domain={[0, 100]} />
                <Tooltip contentStyle={{ background: chart.tooltipBg, border: `1px solid ${chart.grid}` }} />
                <Bar dataKey="pct">{util.map((u, i) => <RCell key={i} fill={u.pct >= 100 ? chart.fail : u.pct >= 85 ? chart.warn : chart.bar} />)}</Bar></BarChart>
            </ResponsiveContainer></div>
            <Table rows={r.util} />
          </Panel>
          <Panel title="Site-count sweep"><Table rows={r.sweep} height={300} /></Panel>
          {r.violations.length > 0 ? <Err msg={"Self-check violations: " + r.violations.join("; ")} /> : <div className="mb-4 text-sm text-pass">Independent verifier: no duplicate channels, no oversubscription, pairs intact.</div>}
          <Panel>
            <div className="mb-3 flex flex-wrap gap-2" role="tablist">
              {TABS.map((t) => <button key={t} role="tab" aria-selected={tab === t} className={btnCls + (tab === t ? " !bg-cyan/30" : "")} onClick={() => setTab(t)}>{t}</button>)}
            </div>
            {tab === TABS[0] && <PinMap run={r.run_id} sites={r.recommended ?? 1} />}
            {tab === TABS[1] && <Table rows={r.cards} />}
            {tab === TABS[2] && r.rails_source === "missing" && <div className="text-sm text-warn">No power result: rails not provided.</div>}
            {tab === TABS[2] && r.rails_source !== "missing" && <><Table rows={r.power} /><div className="h-3" /><Table rows={r.railmap} height={300} /></>}
            {tab === TABS[3] && <Table rows={allRisks(r, job)} sev="Severity" />}
            {tab === TABS[4] && (
              <>
                {!jobId && <div className="text-sm text-slate-400">No advisor run for this result.</div>}
                {jobId && (!job || job.status === "queued" || job.status === "running") && (
                  <div><div className="mb-1 text-sm text-slate-400">Advisor (SI / PDN / socket / ML) {job?.status ?? "queued"}…</div>
                    <div role="progressbar" aria-label="Advisor progress" className="h-2 w-full animate-pulse rounded bg-cyan/40" /></div>
                )}
                {job?.status === "failed" && <Err msg={"Advisor failed: " + (job.error ?? "unknown error")} />}
                {job?.status === "done" && job.result && (
                  <>
                    <div className="mb-2 flex gap-2"><Badge kind="cyan">layers {job.result.layers}</Badge><Badge kind="cyan">{job.result.hs_laminate}</Badge><Badge kind="cyan">{job.result.socket}</Badge></div>
                    <Table rows={job.result.recs} />
                    <p className="mt-2 text-xs text-slate-400">ML trained on {job.result.n_history} SYNTHETIC past boards: advisory only.</p>
                  </>
                )}
              </>
            )}
          </Panel>
        </>
      )}
    </>
  );
}
