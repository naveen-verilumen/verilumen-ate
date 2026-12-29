import { useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Loader2,
  Zap,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { VL_COLORS } from "@verilumen/ui/chartTheme";
import { CHART, CHART_SERIES, tick, tooltipTheme } from "../../dashboard/chartTheme";
import { analyzePMICCyclePower } from "../../../services/pmicCyclePowerApi";
import type {
  AggregatedCycleInterval,
  CyclePowerAnalysisResponse,
} from "../../../types/pmicCyclePower";
import type { PMICScheduleResponse, PowerLimitMode } from "../../../types/pmicScheduling";
import {
  buildSessionGroupedPowerTimeline,
  type SessionSubIntervalPoint,
} from "./cyclePowerChartData";
import "./CyclePowerAnalysisSection.css";

interface CyclePowerAnalysisSectionProps {
  completedSchedule?: PMICScheduleResponse | null;
  completedPowerLimitMw?: number | null;
  completedPowerLimitMode?: PowerLimitMode;
  isSchedulingRunning?: boolean;
  hasFeasibleSchedule?: boolean;
  scheduleRunId?: number;
}

const MARCH_ALGORITHM_OPTIONS = [
  { id: "MARCH_SS", label: "MARCH_SS (Modeled)" },
  { id: "MARCH_C_MINUS", label: "MARCH_C_MINUS (Unsupported in Cycle Model)" },
  { id: "MATS_PLUS", label: "MATS_PLUS (Unsupported in Cycle Model)" },
];

const SERIES_COLORS = CHART_SERIES;

export function CyclePowerAnalysisSection({
  completedSchedule = null,
  completedPowerLimitMw = null,
  completedPowerLimitMode = "active",
  isSchedulingRunning = false,
  hasFeasibleSchedule = false,
  scheduleRunId = 0,
}: CyclePowerAnalysisSectionProps) {
  const [marchAlgorithm, setMarchAlgorithm] = useState<string>("MARCH_SS");
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<CyclePowerAnalysisResponse | null>(null);
  const [selectedSessionPos, setSelectedSessionPos] = useState<number>(0);
  const [selectedSubIntervalPos, setSelectedSubIntervalPos] = useState<number>(0);
  const [selectedMemoryFilter, setSelectedMemoryFilter] = useState<string>("ALL");
  const activeRunRef = useRef<number>(scheduleRunId);

  const canAnalyze = Boolean(
    hasFeasibleSchedule &&
      completedSchedule &&
      completedSchedule.validation?.is_valid &&
      (completedSchedule.feasibility_status === "OPTIMAL" ||
        completedSchedule.feasibility_status === "FEASIBLE") &&
      completedSchedule.sessions.length > 0 &&
      !isSchedulingRunning,
  );

  // Invalidate any previous cycle-power report whenever a new schedule runs or changes.
  useEffect(() => {
    activeRunRef.current = scheduleRunId;
    setResult(null);
    setError(null);
    setLoading(false);
    setSelectedSessionPos(0);
    setSelectedSubIntervalPos(0);
    setSelectedMemoryFilter("ALL");
  }, [scheduleRunId, completedSchedule, hasFeasibleSchedule]);

  async function handleAnalyze() {
    if (!canAnalyze || !completedSchedule) {
      return;
    }

    const runSnapshot = scheduleRunId;
    setError(null);
    setLoading(true);
    try {
      const response = await analyzePMICCyclePower({
        schedule: completedSchedule,
        power_limit_mw: completedPowerLimitMw,
        power_limit_mode: completedPowerLimitMode,
        algorithm: completedSchedule.algorithm,
        march_algorithm: marchAlgorithm,
        include_intervals: true,
      });
      if (activeRunRef.current !== runSnapshot) {
        return;
      }
      setResult(response);
      if (response.cycle_analysis && response.cycle_analysis.intervals.length > 0) {
        const grouped = buildSessionGroupedPowerTimeline(
          response.cycle_analysis.intervals,
          completedSchedule.sessions,
        );
        const peakSessIdx = response.cycle_analysis.peak_session_index;
        const foundPos = grouped.sessionGroups.findIndex((g) => g.sessionIndex === peakSessIdx);
        const targetSessPos = foundPos >= 0 ? foundPos : 0;
        setSelectedSessionPos(targetSessPos);
        setSelectedSubIntervalPos(grouped.sessionGroups[targetSessPos]?.peakSubIntervalPos ?? 0);
      } else {
        setSelectedSessionPos(0);
        setSelectedSubIntervalPos(0);
      }
      setSelectedMemoryFilter("ALL");
    } catch (err: unknown) {
      if (activeRunRef.current !== runSnapshot) {
        return;
      }
      setResult(null);
      setError(
        err instanceof Error ? err.message : "Failed to run opt-in cycle-level power analysis.",
      );
    } finally {
      if (activeRunRef.current === runSnapshot) {
        setLoading(false);
      }
    }
  }

  const report = result?.cycle_analysis ?? null;
  const intervals = report?.intervals ?? [];

  const controllerKeys = useMemo(() => {
    if (!report) return [];
    const keys = new Set<string>(Object.keys(report.per_controller_peak_power_mw));
    for (const iv of report.intervals) {
      for (const k of Object.keys(iv.per_controller_power_mw)) {
        keys.add(k);
      }
    }
    return [...keys].sort();
  }, [report]);

  const memoryKeys = useMemo(() => {
    if (!report) return [];
    const keys = new Set<string>(Object.keys(report.per_memory_active_energy_uj));
    for (const iv of report.intervals) {
      for (const k of Object.keys(iv.per_memory_power_mw)) {
        keys.add(k);
      }
    }
    return [...keys].sort();
  }, [report]);

  const displayedMemoryKeys = useMemo(() => {
    if (selectedMemoryFilter !== "ALL") {
      return memoryKeys.filter((k) => k === selectedMemoryFilter);
    }
    return memoryKeys.slice(0, 6);
  }, [memoryKeys, selectedMemoryFilter]);

  const sessionTimeline = useMemo(
    () => buildSessionGroupedPowerTimeline(intervals, completedSchedule?.sessions),
    [intervals, completedSchedule?.sessions],
  );

  const totalChartData = useMemo(() => {
    const pts = sessionTimeline.chartPoints;
    if (pts.length === 0) return [];
    const last = pts[pts.length - 1];
    return [
      ...pts,
      {
        ...last,
        startUs: sessionTimeline.totalMakespanUs,
      },
    ];
  }, [sessionTimeline]);

  const controllerChartData = useMemo(() => {
    return intervals.map((iv) => {
      const row: Record<string, number> = {
        startUs: Number(iv.start_us.toFixed(2)),
      };
      for (const ctrl of controllerKeys) {
        row[ctrl] = Number((iv.per_controller_power_mw[ctrl] ?? 0).toFixed(4));
      }
      return row;
    });
  }, [intervals, controllerKeys]);

  const memoryChartData = useMemo(() => {
    return intervals.map((iv) => {
      const row: Record<string, number> = {
        startUs: Number(iv.start_us.toFixed(2)),
      };
      for (const mem of displayedMemoryKeys) {
        row[mem] = Number((iv.per_memory_power_mw[mem] ?? 0).toFixed(4));
      }
      return row;
    });
  }, [intervals, displayedMemoryKeys]);

  const sessionGroups = sessionTimeline.sessionGroups;
  const selectedSession =
    sessionGroups.length > 0
      ? sessionGroups[Math.min(Math.max(selectedSessionPos, 0), sessionGroups.length - 1)]
      : null;

  const selectedInterval: AggregatedCycleInterval | null =
    selectedSession && selectedSession.rawIntervals.length > 0
      ? selectedSession.rawIntervals[
          Math.min(Math.max(selectedSubIntervalPos, 0), selectedSession.rawIntervals.length - 1)
        ]
      : null;

  function handleSelectSession(pos: number) {
    const clamped = Math.min(Math.max(pos, 0), Math.max(0, sessionGroups.length - 1));
    setSelectedSessionPos(clamped);
    setSelectedSubIntervalPos(sessionGroups[clamped]?.peakSubIntervalPos ?? 0);
  }

  return (
    <section
      aria-label="Opt-in Cycle-Level Power Analysis"
      className="cycle-power-section space-y-5"
    >
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-base font-semibold text-white">
            Cycle-Level Power Analysis (Time-Resolved)
          </h2>
        </div>
      </div>

      {/* Source Schedule Context & Opt-In Controls */}
      <div className="grid grid-cols-1 gap-3 md:grid-cols-12 items-end">
        <div className="md:col-span-6 rounded-lg border border-line bg-slate-900/70 px-3.5 py-2 text-xs">
          <span className="block text-[10px] font-semibold uppercase tracking-wider text-slate-400">
            Completed Schedule Context
          </span>
          {canAnalyze && completedSchedule ? (
            <p className="mt-1 font-mono text-slate-200">
              {completedSchedule.algorithm.toUpperCase()} •{" "}
              {completedPowerLimitMw !== null ? `${completedPowerLimitMw} mW` : completedSchedule.scenario_label}{" "}
              ({completedPowerLimitMode === "total" ? "Total: Active + Leakage" : "Active Only"}) •{" "}
              {completedSchedule.total_makespan_ms.toFixed(5)} ms • {completedSchedule.session_count} sessions
            </p>
          ) : (
            <p className="mt-1 text-slate-400" data-testid="cycle-power-disabled-reason">
              {isSchedulingRunning
                ? "Scheduling run in progress — analysis will unlock once a feasible schedule completes."
                : "Run a feasible schedule above first to enable opt-in Cycle-Level Power Analysis."}
            </p>
          )}
        </div>

        <div className="md:col-span-3">
          <label
            htmlFor="cycle-power-march-select"
            className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-1"
          >
            March Algorithm
          </label>
          <select
            id="cycle-power-march-select"
            value={marchAlgorithm}
            onChange={(e) => setMarchAlgorithm(e.target.value)}
            disabled={!canAnalyze || loading}
            className="w-full rounded-lg border border-line bg-slate-900 px-3 py-2 text-sm text-white focus:border-accent focus:outline-none"
          >
            {MARCH_ALGORITHM_OPTIONS.map((opt) => (
              <option key={opt.id} value={opt.id}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>

        <div className="md:col-span-3">
          <button
            type="button"
            data-testid="run-cycle-power-btn"
            onClick={() => void handleAnalyze()}
            disabled={!canAnalyze || loading}
            className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-accent px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-accent/90 transition-colors"
          >
            {loading ? (
              <>
                <Loader2 size={16} className="animate-spin" />
                <span>Analyzing Cycle Power...</span>
              </>
            ) : (
              <>
                <Activity size={16} />
                <span>Run Cycle-Level Power Analysis</span>
              </>
            )}
          </button>
        </div>
      </div>

      {/* Loading Indicator */}
      {loading ? (
        <div
          role="status"
          aria-live="polite"
          className="flex items-center gap-2 rounded-lg border border-accent/30 bg-accent/10 p-3 text-xs text-accent"
        >
          <Loader2 size={16} className="animate-spin shrink-0" />
          <span>Running opt-in cycle-level power aggregation...</span>
        </div>
      ) : null}

      {/* Error Banner */}
      {error ? (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-lg border border-red-500/40 bg-red-500/10 p-3.5 text-sm text-red-200"
        >
          <AlertTriangle size={18} className="mt-0.5 shrink-0 text-red-300" />
          <div>
            <p className="font-semibold">Cycle-Level Power Analysis Error</p>
            <p className="text-xs text-red-100/90 mt-0.5">{error}</p>
          </div>
        </div>
      ) : null}

      {/* Infeasible Schedule Result */}
      {result && !result.is_feasible ? (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-lg border border-amber-500/40 bg-amber-500/10 p-4 text-sm text-amber-100"
        >
          <AlertTriangle size={18} className="mt-0.5 shrink-0 text-amber-300" />
          <div>
            <p className="font-semibold">
              Schedule {result.feasibility_status} ({result.algorithm.toUpperCase()})
            </p>
            <p className="text-xs text-amber-200/90 mt-1">
              {result.rejection_reason ??
                "No feasible schedule exists under the requested power constraints; cycle-level power timeline cannot be generated."}
            </p>
          </div>
        </div>
      ) : null}

      {/* Feasible Analysis Results */}
      {result && result.is_feasible && report ? (
        <div className="space-y-5">
          {/* Provenance Strip */}
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-slate-200">
                {report.algorithm.toUpperCase()}
              </span>
              <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-slate-200">
                {report.march_algorithm}
              </span>
            </div>
            <span className="font-mono text-[11px] text-slate-400">{result.provenance}</span>
          </div>

          {/* Summary KPIs */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="cycle-power-kpi">
              <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                Time-Weighted Avg Power
              </p>
              <p className="mt-1 font-mono text-lg font-bold text-white">
                {report.time_weighted_avg_total_power_mw.toFixed(3)} mW
              </p>
              <p className="mt-0.5 text-[11px] text-slate-400">
                Active avg: {report.time_weighted_avg_active_power_mw.toFixed(3)} mW
              </p>
            </div>

            <div className="cycle-power-kpi">
              <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                Peak Power
              </p>
              <p className="mt-1 font-mono text-lg font-bold text-amber-300">
                {report.peak_total_power_mw.toFixed(3)} mW
              </p>
              <p className="mt-0.5 text-[11px] text-slate-400">
                Active peak: {report.peak_active_power_mw.toFixed(3)} mW
              </p>
            </div>

            <div className="cycle-power-kpi">
              <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                Peak Current & Timestamp
              </p>
              <p className="mt-1 font-mono text-lg font-bold text-cyan-300">
                {report.peak_total_current_ma.toFixed(3)} mA
              </p>
              <p className="mt-0.5 text-[11px] text-slate-400">
                @ {report.peak_timestamp_us.toFixed(2)} µs (Tick {report.peak_aligned_tick}, Session{" "}
                {sessionGroups.find((g) => g.sessionIndex === report.peak_session_index)?.sessionNumber ?? 1})
              </p>
            </div>
          </div>

          {/* Total Power Over Time */}
          <div className="cycle-power-chart-card space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300 flex items-center gap-1.5">
                <Zap size={14} className="text-accent" />
                <span>Total Power Over Time (Session-Grouped, mW vs µs)</span>
              </h3>
              <span className="text-[11px] font-mono text-slate-400">
                {sessionTimeline.sessionGroups.length} sessions ({intervals.length} sub-intervals) • Makespan{" "}
                {report.total_makespan_us.toFixed(2)} µs
              </span>
            </div>
            <div className="h-60 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={totalChartData}>
                  <CartesianGrid stroke={CHART.grid} strokeDasharray="3 3" />
                  {sessionTimeline.sessionGroups.map((sess, idx) => (
                    <ReferenceArea
                      key={`sess-band-${sess.sessionIndex}`}
                      x1={sess.startUs}
                      x2={sess.endUs}
                      fill={idx % 2 === 0 ? VL_COLORS.panelElevated : VL_COLORS.panelDeep}
                      fillOpacity={0.55}
                      ifOverflow="extendDomain"
                    />
                  ))}
                  {sessionTimeline.sessionGroups.map((sess) => (
                    <ReferenceLine
                      key={`sess-line-${sess.sessionIndex}`}
                      x={sess.startUs}
                      stroke={CHART.axis}
                      strokeDasharray="4 3"
                      label={{
                        value: `S${sess.sessionNumber}`,
                        position: "insideTopLeft",
                        fill: CHART.label,
                        fontSize: 10,
                      }}
                    />
                  ))}
                  <XAxis
                    type="number"
                    dataKey="startUs"
                    domain={[0, sessionTimeline.totalMakespanUs || "auto"]}
                    stroke={CHART.axis}
                    tick={tick}
                    tickFormatter={(v: number) => `${Number(v).toFixed(0)}µs`}
                  />
                  <YAxis stroke={CHART.axis} tick={tick} unit=" mW" />
                  <Tooltip content={<SessionPowerTooltip />} />
                  <Legend wrapperStyle={{ fontSize: "11px" }} />
                  <Area
                    type="stepAfter"
                    dataKey="totalPowerMw"
                    name="Total Power (mW)"
                    stroke={CHART.primary}
                    fill={CHART.primary}
                    fillOpacity={0.22}
                    isAnimationActive={false}
                  />
                  <Area
                    type="stepAfter"
                    dataKey="activePowerMw"
                    name="Active Power (mW)"
                    stroke={CHART.pass}
                    fill={CHART.pass}
                    fillOpacity={0.15}
                    isAnimationActive={false}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Controller & Memory Power Over Time */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="cycle-power-chart-card space-y-2">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300 flex items-center gap-1.5">
                  <Cpu size={14} className="text-emerald-400" />
                  <span>Controller Power Over Time (mW)</span>
                </h3>
                <span className="text-[11px] font-mono text-slate-400">
                  {controllerKeys.length} controllers
                </span>
              </div>
              <div className="h-52 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={controllerChartData}>
                    <CartesianGrid stroke={CHART.grid} strokeDasharray="3 3" />
                    <XAxis
                      dataKey="startUs"
                      stroke={CHART.axis}
                      tick={tick}
                      tickFormatter={(v: number) => `${v}µs`}
                    />
                    <YAxis stroke={CHART.axis} tick={tick} />
                    <Tooltip {...tooltipTheme} />
                    <Legend wrapperStyle={{ fontSize: "11px" }} />
                    {controllerKeys.map((ctrl, idx) => (
                      <Line
                        key={ctrl}
                        type="stepAfter"
                        dataKey={ctrl}
                        stroke={SERIES_COLORS[idx % SERIES_COLORS.length]}
                        dot={false}
                        strokeWidth={2}
                        isAnimationActive={false}
                      />
                    ))}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="cycle-power-chart-card space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                  Memory Power Over Time (mW)
                </h3>
                <select
                  aria-label="Filter memory power series"
                  value={selectedMemoryFilter}
                  onChange={(e) => setSelectedMemoryFilter(e.target.value)}
                  className="rounded border border-line bg-slate-900 px-2 py-1 text-[11px] font-mono text-slate-200"
                >
                  <option value="ALL">Top 6 Memories</option>
                  {memoryKeys.map((mem) => (
                    <option key={mem} value={mem}>
                      {mem}
                    </option>
                  ))}
                </select>
              </div>
              <div className="h-52 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={memoryChartData}>
                    <CartesianGrid stroke={CHART.grid} strokeDasharray="3 3" />
                    <XAxis
                      dataKey="startUs"
                      stroke={CHART.axis}
                      tick={tick}
                      tickFormatter={(v: number) => `${v}µs`}
                    />
                    <YAxis stroke={CHART.axis} tick={tick} />
                    <Tooltip {...tooltipTheme} />
                    <Legend wrapperStyle={{ fontSize: "11px" }} />
                    {displayedMemoryKeys.map((mem, idx) => (
                      <Line
                        key={mem}
                        type="stepAfter"
                        dataKey={mem}
                        stroke={SERIES_COLORS[idx % SERIES_COLORS.length]}
                        dot={false}
                        strokeWidth={1.75}
                        isAnimationActive={false}
                      />
                    ))}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Session & Operations Inspector */}
          {selectedSession && selectedInterval ? (
            <div className="cycle-power-chart-card space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-200">
                    Session Power & Active March Operations
                  </h3>
                  <p className="text-[11px] text-slate-400 font-mono mt-0.5">
                    {selectedSession.sessionLabel} of {sessionGroups.length} •{" "}
                    {selectedSession.startUs.toFixed(2)} – {selectedSession.endUs.toFixed(2)} µs •
                    Peak {selectedSession.peakTotalPowerMw.toFixed(3)} mW (Avg{" "}
                    {selectedSession.avgTotalPowerMw.toFixed(3)} mW)
                  </p>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    aria-label="Previous scheduling session"
                    onClick={() => handleSelectSession(selectedSessionPos - 1)}
                    disabled={selectedSessionPos <= 0}
                    className="rounded border border-line bg-slate-900 p-1.5 text-slate-300 hover:bg-slate-800"
                  >
                    <ChevronLeft size={14} />
                  </button>
                  <select
                    aria-label="Select scheduling session"
                    data-testid="cycle-power-session-select"
                    value={selectedSessionPos}
                    onChange={(e) => handleSelectSession(Number(e.target.value))}
                    className="rounded border border-line bg-slate-900 px-2.5 py-1 text-xs font-mono text-white"
                  >
                    {sessionGroups.map((sess, idx) => (
                      <option key={sess.sessionIndex} value={idx}>
                        {sess.sessionLabel}: {sess.startUs.toFixed(2)}–{sess.endUs.toFixed(2)} µs (Peak{" "}
                        {sess.peakTotalPowerMw.toFixed(2)} mW)
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    aria-label="Next scheduling session"
                    onClick={() => handleSelectSession(selectedSessionPos + 1)}
                    disabled={selectedSessionPos >= sessionGroups.length - 1}
                    className="rounded border border-line bg-slate-900 p-1.5 text-slate-300 hover:bg-slate-800"
                  >
                    <ChevronRight size={14} />
                  </button>
                </div>
              </div>

              {/* Intra-session sub-interval selector (preserves step changes from early memory finishes) */}
              {selectedSession.rawIntervals.length > 1 ? (
                <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono">
                  <span className="text-slate-400">Intra-session sub-intervals:</span>
                  {selectedSession.rawIntervals.map((sub, subIdx) => (
                    <button
                      key={sub.interval_index}
                      type="button"
                      data-testid={`sub-interval-btn-${subIdx}`}
                      onClick={() => setSelectedSubIntervalPos(subIdx)}
                      className={`rounded border px-2 py-1 transition-colors ${
                        subIdx === selectedSubIntervalPos
                          ? "border-accent bg-accent/15 text-accent font-semibold"
                          : "border-line bg-slate-900/70 text-slate-300 hover:border-slate-500"
                      }`}
                    >
                      #{subIdx + 1}: {sub.start_us.toFixed(2)}–{sub.end_us.toFixed(2)} µs (
                      {sub.total_power_mw.toFixed(2)} mW)
                    </button>
                  ))}
                </div>
              ) : null}

              {/* Snapshot summary at selected sub-interval within session */}
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 text-xs font-mono">
                <div className="rounded border border-line/70 bg-slate-900/60 p-2">
                  <span className="text-[10px] uppercase text-slate-400 block">
                    Total Power ({selectedInterval.start_us.toFixed(2)}–{selectedInterval.end_us.toFixed(2)} µs)
                  </span>
                  <span className="text-white font-semibold">
                    {selectedInterval.total_power_mw.toFixed(3)} mW
                  </span>
                </div>
                <div className="rounded border border-line/70 bg-slate-900/60 p-2">
                  <span className="text-[10px] uppercase text-slate-400 block">Active Power</span>
                  <span className="text-emerald-300 font-semibold">
                    {selectedInterval.active_power_mw.toFixed(3)} mW
                  </span>
                </div>
                <div className="rounded border border-line/70 bg-slate-900/60 p-2">
                  <span className="text-[10px] uppercase text-slate-400 block">Idle Leakage</span>
                  <span className="text-slate-300 font-semibold">
                    {selectedInterval.idle_leakage_power_mw.toFixed(3)} mW
                  </span>
                </div>
                <div className="rounded border border-line/70 bg-slate-900/60 p-2">
                  <span className="text-[10px] uppercase text-slate-400 block">Total Current</span>
                  <span className="text-cyan-300 font-semibold">
                    {selectedInterval.total_current_ma.toFixed(3)} mA
                  </span>
                </div>
              </div>

              {/* Cycle Counter Legend */}
              <div className="flex flex-wrap gap-x-6 gap-y-1 text-[11px] text-slate-400">
                <span>
                  <strong className="text-slate-200">
                    Global Cycle ({report.aligned_grid_mhz} MHz, {report.aligned_tick_us} µs/tick):
                  </strong>{" "}
                  Continuous across all sessions (never resets).
                </span>
                <span>
                  <strong className="text-slate-200">Memory-Local Cycle (March):</strong>{" "}
                  Individual memory&apos;s March execution cycle_index.
                </span>
              </div>

              {/* Active Operations Table */}
              <div className="overflow-x-auto rounded-lg border border-line/60">
                <table className="w-full text-left text-xs font-mono">
                  <thead className="bg-slate-900/70 text-slate-400">
                    <tr>
                      <th className="px-3 py-2">Memory ID</th>
                      <th className="px-3 py-2">Controller</th>
                      <th className="px-3 py-2">Domain</th>
                      <th className="px-3 py-2">
                        Global Cycle ({report.aligned_grid_mhz} MHz)
                      </th>
                      <th className="px-3 py-2">Memory-Local Cycle (March)</th>
                      <th className="px-3 py-2">Operation</th>
                      <th className="px-3 py-2">Active Power</th>
                      <th className="px-3 py-2">Current</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line/40 text-slate-200">
                    {selectedInterval.active_cycle_snapshots.map((op) => (
                      <tr key={`${op.memory_id}-${op.local_cycle_index}`}>
                        <td className="px-3 py-1.5 font-semibold text-accent">{op.memory_id}</td>
                        <td className="px-3 py-1.5">{op.controller_id}</td>
                        <td className="px-3 py-1.5">{op.power_domain_id}</td>
                        <td
                          className="px-3 py-1.5 text-cyan-300"
                          title={`Continuous ${report.aligned_tick_us} µs/tick span: ${selectedInterval.aligned_start_tick}–${selectedInterval.aligned_end_tick}`}
                        >
                          {selectedInterval.aligned_start_tick}
                        </td>
                        <td className="px-3 py-1.5">{op.local_cycle_index}</td>
                        <td className="px-3 py-1.5 text-amber-300">{op.operation}</td>
                        <td className="px-3 py-1.5">{op.active_power_mw.toFixed(3)} mW</td>
                        <td className="px-3 py-1.5">{op.current_ma.toFixed(3)} mA</td>
                      </tr>
                    ))}
                    {selectedInterval.active_cycle_snapshots.length === 0 ? (
                      <tr>
                        <td colSpan={8} className="px-3 py-3 text-center text-slate-400">
                          No active memory operations recorded in this interval.
                        </td>
                      </tr>
                    ) : null}
                  </tbody>
                </table>
              </div>
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}

interface SessionPowerTooltipProps {
  active?: boolean;
  payload?: Array<{ payload?: SessionSubIntervalPoint }>;
}

function SessionPowerTooltip({ active, payload }: SessionPowerTooltipProps) {
  const pt = payload?.[0]?.payload;
  if (!active || !pt) {
    return null;
  }

  return (
    <div className="rounded-lg border border-line bg-tooltip p-3 text-xs shadow-xl space-y-1.5">
      <div className="flex items-center justify-between gap-4 border-b border-line/60 pb-1">
        <span className="font-semibold text-accent">{pt.sessionLabel}</span>
        <span className="font-mono text-[11px] text-slate-400">
          Sub-interval {pt.subIntervalNumber}/{pt.subIntervalCount}
        </span>
      </div>
      <div className="font-mono text-[11px] text-slate-300">
        {pt.startUs.toFixed(2)} – {pt.endUs.toFixed(2)} µs ({pt.startMs.toFixed(4)} – {pt.endMs.toFixed(4)} ms)
      </div>
      <div className="grid grid-cols-2 gap-x-4 gap-y-0.5 font-mono text-[11px]">
        <span className="text-slate-400">Total Power:</span>
        <span className="text-right font-semibold text-white">{pt.totalPowerMw.toFixed(3)} mW</span>
        <span className="text-slate-400">Active Power:</span>
        <span className="text-right text-emerald-300">{pt.activePowerMw.toFixed(3)} mW</span>
        <span className="text-slate-400">Idle Leakage:</span>
        <span className="text-right text-slate-300">{pt.leakagePowerMw.toFixed(3)} mW</span>
        <span className="text-slate-400">Total Current:</span>
        <span className="text-right text-cyan-300">{pt.totalCurrentMa.toFixed(3)} mA</span>
        <span className="text-slate-400">Session Peak:</span>
        <span className="text-right text-amber-300">{pt.sessionPeakTotalPowerMw.toFixed(3)} mW</span>
        <span className="text-slate-400">Active Memories:</span>
        <span className="text-right text-slate-200">{pt.activeMemoryCount}</span>
      </div>
    </div>
  );
}
