import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Circle,
  Clock,
  Cpu,
  Info,
  Loader2,
  Sparkles,
} from "lucide-react";
import type {
  PMICComparisonItem,
  PMICComparisonResponse,
  PMICRecommendResponse,
  PMICScenarioConfigResponse,
  PMICScheduleResponse,
  PMICSessionResponse,
  PowerLimitMode,
} from "../../../types/pmicScheduling";
import {
  DEFAULT_ARCHITECTURE_VERSION,
  DEFAULT_DATASET_VERSION,
  fetchDiscoveredSupplies,
  type DiscoveredSupplyInfo,
} from "../../../services/memoryProfiles";
import {
  fetchPMICScenarios,
  optimizePMICCustomSchedule,
  recommendPMICSchedule,
} from "../../../services/pmicApi";
import { formatDuration } from "../../../utils/formatDuration";
import { CyclePowerAnalysisSection } from "../cycle_power/CyclePowerAnalysisSection";
import {
  SupplyPowerHeadroomTable,
  SupplyPowerLimitsInput,
} from "./SupplyPowerLimitsPanel";
import {
  buildSupplyHeadroomRows,
  getDefaultSupplyInputsForDataset,
  parseAndValidateSupplyPowerLimits,
} from "./supplyPowerHeadroom";
import { ScheduleVisualizationPanel } from "./ScheduleVisualizationPanel";
import { canonicalizeScheduleSessions } from "../../scheduling_visualization_lab/deriveSchedule";

/**
 * Determine the Result column status:
 * - OPTIMAL: CP-SAT mathematically proved optimality.
 * - FEASIBLE: Valid schedule, optimality unproven (all valid heuristics or non-optimal CP-SAT).
 * - INFEASIBLE: No valid schedule found or constraints violated.
 * - TIMEOUT: Solver stopped without finding a valid schedule.
 */
function getAlgorithmComparisonResult(
  row: PMICComparisonItem
): "OPTIMAL" | "FEASIBLE" | "INFEASIBLE" | "TIMEOUT" {
  if (row.solver_status === "TIMEOUT" || row.feasibility_status === "TIMEOUT") {
    return "TIMEOUT";
  }

  if (
    !row.is_valid ||
    row.feasibility_status === "INFEASIBLE" ||
    row.solver_status === "INFEASIBLE" ||
    row.makespan_ms <= 0
  ) {
    return "INFEASIBLE";
  }

  // OPTIMAL is ONLY for CP-SAT when solver status is OPTIMAL and feasibility status is OPTIMAL
  const isCPSAT = row.algorithm.toLowerCase().includes("cpsat");
  if (isCPSAT && row.solver_status === "OPTIMAL" && row.feasibility_status === "OPTIMAL") {
    return "OPTIMAL";
  }

  // Valid heuristic or valid non-proven-optimal schedule
  return "FEASIBLE";
}

interface ReferenceScenario {
  label: string;
  value: number;
  isInf: boolean;
}

const DEFAULT_GLOBAL_PRESET_MW = 11;

const REFERENCE_SCENARIOS: ReferenceScenario[] = [
  { label: "Nominal", value: 80, isInf: false },
  { label: "Moderate", value: 11, isInf: false },
  { label: "Strict", value: 8, isInf: false },
  { label: "Experimental", value: 5, isInf: false },
  { label: "Infeasible under current Core SRAM requirements", value: 4, isInf: true },
];

export interface AlgorithmOption {
  id: string;
  name: string;
  code: string;
  badge: string;
  badgeColor: string;
  explanation: string;
}

export const ALGORITHM_OPTIONS: AlgorithmOption[] = [
  {
    id: "auto",
    name: "Auto (Recommend Best)",
    code: "AUTO",
    badge: "Recommended",
    badgeColor: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
    explanation:
      "Evaluates all available scheduling algorithms and selects the valid schedule with the lowest makespan. If several share that makespan, a proven-optimal solver result is preferred; otherwise the order is FFD, LPT, FF, CP-SAT, Serial.",
  },
  {
    id: "cpsat",
    name: "CP-SAT — Constraint Programming",
    code: "CP-SAT",
    badge: "Exact Optimizer",
    badgeColor: "bg-indigo-500/15 text-indigo-300 border-indigo-500/30",
    explanation:
      "Uses mathematical optimization to find the best schedule under the defined constraints.",
  },
  {
    id: "first_fit_decreasing",
    name: "FFD — First Fit Decreasing",
    code: "FFD",
    badge: "Greedy Heuristic",
    badgeColor: "bg-cyan-500/15 text-cyan-300 border-cyan-500/30",
    explanation:
      "Sorts memory tests by decreasing execution duration and places each test into the first suitable available session.",
  },
  {
    id: "longest_processing_time",
    name: "LPT — Longest Processing Time",
    code: "LPT",
    badge: "Heuristic",
    badgeColor: "bg-sky-500/15 text-sky-300 border-sky-500/30",
    explanation:
      "Prioritizes longer tests and distributes them across available sessions to balance workload.",
  },
  {
    id: "first_fit",
    name: "FF — First Fit",
    code: "FF",
    badge: "Heuristic",
    badgeColor: "bg-blue-500/15 text-blue-300 border-blue-500/30",
    explanation:
      "Places each test into the first suitable available session, following the existing input order.",
  },
  {
    id: "serial",
    name: "Serial — Sequential Scheduling",
    code: "SERIAL",
    badge: "Baseline",
    badgeColor: "bg-slate-500/15 text-slate-300 border-slate-500/30",
    explanation:
      "Executes memory tests one after another without parallel execution.",
  },
];

interface UnifiedScheduleView {
  powerLimitMw: number | null;
  powerLimitMode: PowerLimitMode;
  peakTotalPowerMw: number | null;
  configuredSupplyCaps: Record<string, number>;
  supplyPowerHeadroom: Record<string, number>;
  isFeasible: boolean;
  feasibilityStatus: string;
  solverStatus: string;
  algorithmCode: string;
  algorithmName: string;
  algorithmType: string;
  optimalityClaim: string;
  rejectionReason: string | null;
  totalMakespanMs: number;
  timeSavingsPct: number;
  sessionCount: number;
  peakPowerMw: number;
  powerHeadroomMw: number | null;
  controllerAllocations: Record<string, number>;
  schedule: PMICScheduleResponse | null;
  comparison: PMICComparisonResponse | null;
  isAutoMode: boolean;
  recommendationReason: string | null;
  tiedBestAlgorithms: string[];
}

export interface PMICAnalyticsProps {
  architectureVersion?: string;
  datasetVersion?: string;
}

export function PMICAnalytics({
  architectureVersion = DEFAULT_ARCHITECTURE_VERSION,
  datasetVersion = DEFAULT_DATASET_VERSION,
}: PMICAnalyticsProps = {}) {
  const [powerInput, setPowerInput] = useState<string>("");
  const [globalPresetMw, setGlobalPresetMw] = useState<number>(DEFAULT_GLOBAL_PRESET_MW);
  const [powerLimitMode, setPowerLimitMode] = useState<PowerLimitMode>("active");
  const [discoveredSupplies, setDiscoveredSupplies] = useState<DiscoveredSupplyInfo[]>([]);
  const [loadingSupplies, setLoadingSupplies] = useState<boolean>(true);
  const [supplyLoadError, setSupplyLoadError] = useState<string | null>(null);
  const [supplyInputs, setSupplyInputs] = useState<Record<string, string>>({});
  const [supplyErrors, setSupplyErrors] = useState<Record<string, string>>({});
  const [selectedAlgorithm, setSelectedAlgorithm] = useState<string>("auto");
  const [unifiedResult, setUnifiedResult] = useState<UnifiedScheduleView | null>(null);
  const [detailSessionIndex, setDetailSessionIndex] = useState<number | null>(null);
  const [expandedComparisonAlgorithm, setExpandedComparisonAlgorithm] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [inputError, setInputError] = useState<string | null>(null);
  const [hasOptimized, setHasOptimized] = useState<boolean>(false);
  const [showCharts, setShowCharts] = useState<boolean>(false);
  const [scheduleRunId, setScheduleRunId] = useState<number>(0);
  const hasUserEditedSuppliesRef = useRef<boolean>(false);

  useEffect(() => {
    const controller = new AbortController();
    hasUserEditedSuppliesRef.current = false;
    // Clear stale supply inputs and results whenever the active dataset/profile changes
    setSupplyInputs({});
    setSupplyErrors({});
    setUnifiedResult(null);
    setHasOptimized(false);
    setShowCharts(false);
    setError(null);
    setInputError(null);
    setDetailSessionIndex(null);
    setExpandedComparisonAlgorithm(null);
    setScheduleRunId((id) => id + 1);

    setLoadingSupplies(true);
    setSupplyLoadError(null);
    fetchPMICScenarios()
      .then((scenarios) => {
        if (controller.signal.aborted) return;
        const modeled =
          scenarios.find((s) => s.scenario_id === "sensitivity_moderate" && s.global_power_cap_mw !== null) ??
          scenarios.find((s) => s.global_power_cap_mw !== null && s.scenario_id !== "nominal_unconstrained");
        if (modeled?.global_power_cap_mw) {
          setGlobalPresetMw(modeled.global_power_cap_mw);
        }
      })
      .catch(() => {
        // Keep fallback global preset when scenarios endpoint is unavailable
      });
    fetchDiscoveredSupplies(architectureVersion, datasetVersion, controller.signal)
      .then((list) => {
        if (controller.signal.aborted) return;
        setDiscoveredSupplies(list);
        setSupplyInputs((prev) =>
          hasUserEditedSuppliesRef.current
            ? prev
            : getDefaultSupplyInputsForDataset(architectureVersion, list),
        );
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted || (err instanceof DOMException && err.name === "AbortError")) return;
        setDiscoveredSupplies([]);
        setSupplyLoadError(
          err instanceof Error ? err.message : "Unable to load power supply list from memory profiles.",
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoadingSupplies(false);
        }
      });
    return () => controller.abort();
  }, [architectureVersion, datasetVersion]);

  async function handleOptimize(overrideAlgorithm?: string) {
    const parsed = parseAndValidateSupplyPowerLimits(powerInput, supplyInputs);
    if (parsed.hasAnyError) {
      setInputError(parsed.globalError);
      setSupplyErrors(parsed.supplyErrors);
      return;
    }

    const val = parsed.globalLimitMw;
    const supCaps = parsed.supplyCapsMw;
    const algoToRun = overrideAlgorithm ?? selectedAlgorithm;

    setInputError(null);
    setSupplyErrors({});
    setError(null);
    setLoading(true);
    setShowCharts(false);
    setDetailSessionIndex(null);
    setExpandedComparisonAlgorithm(null);
    setScheduleRunId((id) => id + 1);

    try {
      if (algoToRun === "auto") {
        // Evaluate all algorithms and recommend lowest-makespan valid schedule
        const rec: PMICRecommendResponse = await recommendPMICSchedule(val, powerLimitMode, supCaps);
        const unified: UnifiedScheduleView = {
          powerLimitMw: rec.power_limit_mw,
          powerLimitMode: rec.power_limit_mode ?? powerLimitMode,
          peakTotalPowerMw: rec.peak_total_power_mw ?? null,
          configuredSupplyCaps: supCaps,
          supplyPowerHeadroom: rec.supply_power_headroom_mw ?? {},
          isFeasible: rec.is_feasible,
          feasibilityStatus: rec.feasibility_status,
          solverStatus: rec.solver_status,
          algorithmCode: rec.winning_algorithm_code,
          algorithmName: rec.winning_algorithm.replace(/_/g, " ").toUpperCase(),
          algorithmType: rec.winning_algorithm_type,
          optimalityClaim: rec.optimality_claim,
          rejectionReason: rec.rejection_reason,
          totalMakespanMs: rec.total_makespan_ms,
          timeSavingsPct: rec.time_savings_vs_serial_pct,
          sessionCount: rec.session_count,
          peakPowerMw: rec.peak_power_mw,
          powerHeadroomMw: rec.power_headroom_mw,
          controllerAllocations: rec.controller_allocation_summary,
          schedule: rec.recommended_schedule,
          comparison: rec.comparison,
          isAutoMode: true,
          recommendationReason: rec.recommendation_reason ?? rec.comparison?.recommendation_reason ?? null,
          tiedBestAlgorithms: rec.tied_best_algorithms ?? rec.comparison?.tied_best_algorithms ?? [],
        };
        setUnifiedResult(unified);
        setShowCharts(true);
      } else {
        // Execute ONLY that specific algorithm
        const sched: PMICScheduleResponse = await optimizePMICCustomSchedule(
          val,
          algoToRun,
          10.0,
          powerLimitMode,
          supCaps,
        );
        const isFeasible =
          sched.validation.is_valid &&
          (sched.feasibility_status === "OPTIMAL" || sched.feasibility_status === "FEASIBLE");
        const opt = ALGORITHM_OPTIONS.find((a) => a.id === algoToRun);

        const headroom =
          sched.power_headroom_mw !== undefined && sched.power_headroom_mw !== null
            ? sched.power_headroom_mw
            : isFeasible && val !== null
            ? Math.round((val - sched.peak_power_mw) * 1000) / 1000
            : null;

        const unified: UnifiedScheduleView = {
          powerLimitMw: val,
          powerLimitMode: sched.power_limit_mode ?? powerLimitMode,
          peakTotalPowerMw: sched.peak_total_power_mw ?? null,
          configuredSupplyCaps: supCaps,
          supplyPowerHeadroom: sched.supply_power_headroom_mw ?? {},
          isFeasible,
          feasibilityStatus: sched.feasibility_status,
          solverStatus: sched.solver_status,
          algorithmCode: opt?.code || sched.algorithm.toUpperCase(),
          algorithmName: opt?.name || sched.algorithm,
          algorithmType: sched.algorithm_type,
          optimalityClaim: sched.optimality_claim,
          rejectionReason: sched.rejection_reason,
          totalMakespanMs: isFeasible ? sched.total_makespan_ms : 0,
          timeSavingsPct: isFeasible ? sched.time_savings_vs_serial_pct : 0,
          sessionCount: isFeasible ? sched.session_count : 0,
          peakPowerMw: isFeasible ? sched.peak_power_mw : 0,
          powerHeadroomMw: headroom,
          controllerAllocations: sched.controller_allocation_summary || {},
          schedule: isFeasible ? sched : null,
          comparison: null,
          isAutoMode: false,
          recommendationReason: null,
          tiedBestAlgorithms: [],
        };
        setUnifiedResult(unified);
        setShowCharts(true);
      }
      setHasOptimized(true);
    } catch (err: unknown) {
      setShowCharts(false);
      setError(err instanceof Error ? err.message : "Failed to run optimization schedule.");
    } finally {
      setLoading(false);
    }
  }

  const activeSchedule = unifiedResult?.schedule ?? null;
  const canonicalSessions = useMemo(
    () => canonicalizeScheduleSessions(activeSchedule?.sessions),
    [activeSchedule?.sessions],
  );
  const selectedSessionEntry = useMemo(
    () => canonicalSessions.find((entry) => entry.rawSessionIndex === detailSessionIndex) ?? null,
    [canonicalSessions, detailSessionIndex],
  );
  const activeComparison = unifiedResult?.comparison ?? null;
  const scenarioConfig = activeComparison?.scenario ?? null;
  const selectedAlgoObj = ALGORITHM_OPTIONS.find((a) => a.id === selectedAlgorithm);
  const supplyHeadroomRows = useMemo(
    () =>
      buildSupplyHeadroomRows(
        discoveredSupplies,
        activeSchedule,
        unifiedResult?.configuredSupplyCaps ?? {},
        unifiedResult?.powerLimitMode ?? powerLimitMode,
      ),
    [discoveredSupplies, activeSchedule, unifiedResult, powerLimitMode],
  );

  return (
    <div className="space-y-[0.55rem]">
      {/* Overview and Silicon Disclaimer Header */}
      <header className="card">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="rounded-md bg-accent/15 px-2.5 py-1 text-xs font-semibold uppercase tracking-wider text-accent">
                PMIC-7A Architecture
              </span>
              <span className="text-xs text-slate-400">
                24 Memories • 4 Dedicated Controllers • 3 Power Domains
              </span>
            </div>
            <h1 className="mt-2">
              Power-Aware MBIST Scheduling
            </h1>
            <p className="mt-1 text-sm text-slate-400">
              Evaluates combinatorial test session groupings under modeled probe power budgets and controller concurrency limits.
            </p>
          </div>
          <div className="rounded-lg border border-line/80 bg-slate-900/60 p-3 text-right">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              Serial Reference Baseline
            </p>
            <p className="font-mono text-xl font-bold text-accent">{formatDuration(46.858, "ms")}</p>
            <p className="text-xs text-slate-400">24 Isolated Sessions</p>
          </div>
        </div>
      </header>

      {error ? (
        <div className="flex items-center gap-2 rounded-lg bg-red-400/10 p-3.5 text-sm text-red-100 border border-red-500/30">
          <AlertTriangle size={18} className="text-red-300 shrink-0" />
          <span>{error}</span>
        </div>
      ) : null}

      {/* STEP 1: Set Power Limit & Reference Guide */}
      <section className="rounded-xl border border-line bg-panel p-5 space-y-4">
        <div>
          <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
            STEP 1 — Set Power Limit
          </h2>
          <p className="mt-1 text-sm text-slate-400">
            Enter the maximum power budget allowed during concurrent memory testing.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Left: Input */}
          <div className="flex flex-col justify-start space-y-4 lg:col-span-5">
            <div>
              <label
                htmlFor="global-power-limit"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-300"
              >
                Global Power Limit
              </label>
              <div className="relative mt-2 flex items-center">
                <input
                  id="global-power-limit"
                  type="number"
                  step="0.1"
                  min="0.1"
                  value={powerInput}
                  onChange={(e) => {
                    setPowerInput(e.target.value);
                    if (inputError) setInputError(null);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      void handleOptimize();
                    }
                  }}
                  placeholder="e.g. 11.0"
                  className="w-full rounded-lg border border-line bg-slate-900/80 px-3.5 py-2.5 pr-14 font-mono text-sm text-white placeholder:text-slate-500 focus:border-accent focus:outline-none focus:ring-1 focus:ring-accent"
                />
                <span className="pointer-events-none absolute right-3 text-xs font-semibold text-slate-400">
                  mW
                </span>
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                <span className="text-[11px] text-slate-400">Preset:</span>
                {(() => {
                  const trimmed = powerInput.trim();
                  const isActive = trimmed !== "" && Math.abs(Number(trimmed) - globalPresetMw) < 1e-6;
                  return (
                    <button
                      type="button"
                      data-testid={`global-preset-${globalPresetMw}`}
                      aria-pressed={isActive}
                      onClick={() => {
                        setPowerInput(String(globalPresetMw));
                        if (inputError) setInputError(null);
                      }}
                      className={`rounded-md border px-2 py-0.5 font-mono text-[11px] transition-colors ${
                        isActive
                          ? "border-accent bg-accent/20 text-accent font-semibold"
                          : "border-line bg-slate-900/70 text-slate-300 hover:border-slate-500 hover:text-white"
                      }`}
                    >
                      {globalPresetMw} mW
                    </button>
                  );
                })()}
              </div>
              {inputError ? (
                <p className="mt-1.5 text-xs text-rose-400 flex items-center gap-1">
                  <AlertTriangle size={13} />
                  <span>{inputError}</span>
                </p>
              ) : null}
            </div>

            <p className="text-xs text-slate-400 leading-relaxed">
              Global power cap applies across all concurrently active memory instances in every session.
            </p>

            <div className="space-y-1.5">
              <span className="block text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Power Limit Mode
              </span>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <button
                  type="button"
                  onClick={() => setPowerLimitMode("active")}
                  aria-pressed={powerLimitMode === "active"}
                  className={`rounded-lg border px-3 py-2 text-left text-xs transition-colors ${
                    powerLimitMode === "active"
                      ? "border-accent bg-accent/15 text-white"
                      : "border-line bg-slate-900/60 text-slate-300 hover:border-slate-500"
                  }`}
                >
                  <span className="block font-semibold">Active Power Limit</span>
                  <span className="block text-[11px] text-slate-400">Default • Active MBIST only</span>
                </button>
                <button
                  type="button"
                  onClick={() => setPowerLimitMode("total")}
                  aria-pressed={powerLimitMode === "total"}
                  className={`rounded-lg border px-3 py-2 text-left text-xs transition-colors ${
                    powerLimitMode === "total"
                      ? "border-accent bg-accent/15 text-white"
                      : "border-line bg-slate-900/60 text-slate-300 hover:border-slate-500"
                  }`}
                >
                  <span className="block font-semibold">Total Power Limit</span>
                  <span className="block text-[11px] text-slate-400">Active + chip leakage (0.80 mW)</span>
                </button>
              </div>
            </div>

            <SupplyPowerLimitsInput
              supplies={discoveredSupplies}
              loadingSupplies={loadingSupplies}
              supplyLoadError={supplyLoadError}
              supplyInputs={supplyInputs}
              supplyErrors={supplyErrors}
              powerLimitMode={powerLimitMode}
              onChangeLimit={(supplyId, value) => {
                hasUserEditedSuppliesRef.current = true;
                setSupplyInputs((prev) => ({ ...prev, [supplyId]: value }));
                setSupplyErrors((prev) => {
                  if (!prev[supplyId]) return prev;
                  const next = { ...prev };
                  delete next[supplyId];
                  return next;
                });
              }}
              onClearAll={() => {
                hasUserEditedSuppliesRef.current = true;
                setSupplyInputs({});
                setSupplyErrors({});
              }}
            />
          </div>

          {/* Right: Informational Reference Guide Table */}
          <div className="lg:col-span-7 self-start rounded-lg border border-line/70 bg-slate-900/50 p-4">
            <div className="flex items-center justify-between pb-2 border-b border-line/60">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                Reference Guide
              </span>
              <span className="text-[11px] text-slate-500">
                Informational • Click row to populate
              </span>
            </div>

            <table className="mt-2 w-full text-left text-xs">
              <thead>
                <tr className="text-slate-400 border-b border-line/40">
                  <th className="pb-1.5 font-medium">Reference scenario</th>
                  <th className="pb-1.5 text-right font-medium">Power</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line/30">
                {REFERENCE_SCENARIOS.map((ref) => (
                  <tr key={ref.label}>
                    <td colSpan={2} className="p-0">
                      <button
                        type="button"
                        title={`Click to set power limit to ${ref.value} mW`}
                        onClick={() => {
                          setPowerInput(String(ref.value));
                          setInputError(null);
                        }}
                        className="group flex w-full items-baseline justify-between gap-3 py-1.5 text-left transition-colors hover:bg-slate-800/60 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-inset focus-visible:ring-accent"
                      >
                        <span
                          className={`pr-2 ${
                            ref.isInf ? "text-rose-300/90 font-medium" : "text-slate-300 group-hover:text-white"
                          }`}
                        >
                          {ref.label}
                        </span>
                        <span className="font-mono font-semibold text-accent group-hover:underline">
                          {ref.value} mW
                        </span>
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>

            <p className="mt-3 text-[11px] text-slate-400 leading-relaxed border-t border-line/40 pt-2.5">
              Reference values indicate global power limits only. Existing domain constraints remain independently enforced. Selecting a reference value does not load its complete canonical scenario configuration.
            </p>
          </div>
        </div>
      </section>

      {/* STEP 2: Select Scheduling Algorithm */}
      <section className="rounded-xl border border-line bg-panel p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
              STEP 2 — Select Scheduling Algorithm
            </h2>
            <p className="mt-1 text-sm text-slate-400">
              Choose an optimization method. Select Auto to evaluate all algorithms and recommend the lowest-makespan schedule.
            </p>
          </div>
          <span className="text-xs font-mono text-accent">
            Selected: {selectedAlgoObj?.code}
          </span>
        </div>

        {/* 6 Algorithm Selection Cards */}
        <div
          role="radiogroup"
          aria-label="Scheduling Algorithm"
          className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3"
        >
          {ALGORITHM_OPTIONS.map((opt) => {
            const isSelected = selectedAlgorithm === opt.id;
            return (
              <div
                key={opt.id}
                role="radio"
                aria-checked={isSelected}
                tabIndex={0}
                onClick={() => setSelectedAlgorithm(opt.id)}
                onKeyDown={(e) => {
                  if (e.key === " " || e.key === "Enter") {
                    setSelectedAlgorithm(opt.id);
                  }
                }}
                className={`group cursor-pointer rounded-xl border p-4 transition-all focus:outline-none focus:ring-1 focus:ring-accent ${
                  isSelected
                    ? "border-accent bg-accent/10 shadow-[0_0_12px_rgba(107,193,242,0.12)] ring-1 ring-accent"
                    : "border-line bg-slate-900/60 hover:border-slate-500 hover:bg-slate-850/80"
                }`}
              >
                {/* Header row: Radio Icon + Name */}
                <div className="flex items-start gap-2.5">
                  {isSelected ? (
                    <CheckCircle2 size={16} className="mt-0.5 text-accent shrink-0" />
                  ) : (
                    <Circle size={16} className="mt-0.5 text-slate-500 group-hover:text-slate-300 shrink-0" />
                  )}
                  <p className={`text-xs font-semibold leading-snug transition-colors ${
                    isSelected ? "text-white" : "text-slate-200 group-hover:text-white"
                  }`}>
                    {opt.name}
                  </p>
                </div>

                {/* Explanation */}
                <p className="mt-2 pl-6 text-xs text-slate-400 leading-relaxed group-hover:text-slate-300">
                  {opt.explanation}
                </p>
              </div>
            );
          })}
        </div>

        {/* Execute Action Bar */}
        <div className="pt-2 flex flex-col sm:flex-row items-center justify-between gap-4 border-t border-line/60">
          <p className="text-xs text-slate-400">
            {selectedAlgorithm === "auto" ? (
              <span className="flex items-center gap-1.5 text-emerald-300">
                <Sparkles size={14} />
                <span>Auto mode evaluates CP-SAT, FFD, LPT, FF &amp; Serial and selects the lowest-makespan schedule.</span>
              </span>
            ) : (
              <span>Executes only <strong>{selectedAlgoObj?.name}</strong> under the specified power cap.</span>
            )}
          </p>

          <button
            onClick={() => void handleOptimize()}
            disabled={loading}
            className="inline-flex w-full sm:w-auto items-center justify-center gap-2 rounded-lg bg-accent px-6 py-2.5 text-sm font-semibold text-ink transition-opacity hover:opacity-95 disabled:opacity-50 shadow-sm shrink-0"
          >
            {loading ? <Loader2 size={16} className="animate-spin" /> : <Clock size={16} />}
            {loading
              ? "Optimizing Schedule…"
              : selectedAlgorithm === "auto"
              ? "Optimize Schedule (Auto Recommend)"
              : `Optimize Schedule (${selectedAlgoObj?.code})`}
          </button>
        </div>
      </section>

      {/* Initial State (Awaiting user execution) */}
      {!hasOptimized && !loading ? (
        <section className="rounded-xl border border-line bg-panel p-8 text-center text-slate-400 space-y-2">
          <Clock size={32} className="mx-auto text-slate-500 opacity-80" />
          <h3 className="text-sm font-semibold text-slate-200">Awaiting User Execution</h3>
          <p className="text-xs text-slate-400 max-w-md mx-auto leading-relaxed">
            Enter a global power limit in mW, pick an algorithm or leave on Auto, and click{" "}
            <strong>Optimize Schedule</strong> to run the optimization.
          </p>
        </section>
      ) : null}

      {/* Loading State */}
      {loading ? (
        <section className="rounded-xl border border-line bg-panel p-8 text-center text-slate-300 space-y-3">
          <Loader2 size={32} className="mx-auto animate-spin text-accent" />
          <h3 className="text-sm font-semibold">
            {selectedAlgorithm === "auto"
              ? "Evaluating Algorithms & Solving Best Schedule"
              : `Executing ${selectedAlgoObj?.name}`}
          </h3>
          <p className="text-xs text-slate-400 max-w-md mx-auto leading-relaxed">
            Evaluating constraints against {powerInput} mW global cap and SoC power domains...
          </p>
        </section>
      ) : null}

      {/* Infeasibility Warning Alert */}
      {hasOptimized && unifiedResult && !unifiedResult.isFeasible ? (
        <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-5 text-red-200 space-y-2">
          <div className="flex items-start gap-3">
            <AlertTriangle size={20} className="mt-0.5 text-red-400 shrink-0" />
            <div className="space-y-1">
              <h3 className="text-sm font-bold text-red-100">
                Mathematically Infeasible Power Limit (
                {unifiedResult.powerLimitMw !== null
                  ? `${unifiedResult.powerLimitMw.toFixed(1)} mW`
                  : "Per-Controller Limits"}
                )
              </h3>
              <p className="text-xs text-red-200 leading-relaxed">
                {unifiedResult.rejectionReason ||
                  "No valid schedule exists under the active power and controller constraints."}
              </p>
            </div>
          </div>
        </div>
      ) : null}

      {/* Schedule Results (KPI Cards) */}
      {hasOptimized && unifiedResult ? (
        <section className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
                {unifiedResult.isAutoMode ? "Recommendation Summary & KPIs" : "Schedule Results & KPIs"}
              </h2>
              <p className="text-xs text-slate-400">
                {unifiedResult.isAutoMode
                  ? unifiedResult.recommendationReason ??
                    `Recommended lowest-makespan schedule: ${unifiedResult.algorithmCode}`
                  : `Executed algorithm: ${unifiedResult.algorithmName}`}
              </p>
            </div>
            <span className="text-xs font-mono text-slate-400">
              Global Limit:{" "}
              {unifiedResult.powerLimitMw !== null
                ? `${unifiedResult.powerLimitMw.toFixed(1)} mW (${unifiedResult.powerLimitMode === "total" ? "Total: Active + Leakage" : "Active"})`
                : "Uncapped (Per-Controller Only)"}
            </span>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5">
            <KpiCard
              label={unifiedResult.isAutoMode ? "Recommended Makespan" : "Scheduled Makespan"}
              value={activeSchedule ? formatDuration(unifiedResult.totalMakespanMs, "ms") : "—"}
              subtext={activeSchedule ? `${unifiedResult.timeSavingsPct.toFixed(1)}% vs serial` : "Infeasible"}
            />
            <KpiCard
              label={unifiedResult.isAutoMode ? "Recommended Algorithm" : "Selected Algorithm"}
              value={unifiedResult.isFeasible ? unifiedResult.algorithmCode : "None"}
              subtext={
                unifiedResult.tiedBestAlgorithms.length > 1
                  ? "Tied makespan; see comparison"
                  : unifiedResult.isFeasible
                  ? unifiedResult.algorithmType.replace("_", " ")
                  : "Infeasible"
              }
            />
            <KpiCard
              label="Sessions"
              value={activeSchedule ? String(unifiedResult.sessionCount) : "0"}
              subtext={activeSchedule ? `${unifiedResult.sessionCount} grouped sessions` : "0 sessions"}
            />
            <KpiCard
              label={
                unifiedResult.powerLimitMode === "total" && unifiedResult.peakTotalPowerMw !== null
                  ? "Peak Total Power"
                  : "Peak Session Power"
              }
              value={
                activeSchedule
                  ? unifiedResult.powerLimitMode === "total" && unifiedResult.peakTotalPowerMw !== null
                    ? `${unifiedResult.peakTotalPowerMw.toFixed(2)} mW`
                    : `${unifiedResult.peakPowerMw.toFixed(2)} mW`
                  : "—"
              }
              subtext={
                unifiedResult.powerLimitMode === "total" && unifiedResult.peakTotalPowerMw !== null
                  ? `Active: ${unifiedResult.peakPowerMw.toFixed(2)} mW • Limit: ${
                      unifiedResult.powerLimitMw !== null ? `${unifiedResult.powerLimitMw.toFixed(1)} mW` : "Per-Ctrl"
                    }`
                  : `Limit: ${
                      unifiedResult.powerLimitMw !== null ? `${unifiedResult.powerLimitMw.toFixed(1)} mW` : "Per-Ctrl"
                    }`
              }
            />
            <KpiCard
              label="Power Headroom"
              value={
                unifiedResult.powerHeadroomMw !== null
                  ? `+${unifiedResult.powerHeadroomMw.toFixed(2)} mW`
                  : "—"
              }
              subtext={
                unifiedResult.powerLimitMode === "total"
                  ? "Margin to total limit (Active + Leakage)"
                  : "Margin to active limit"
              }
              highlight={unifiedResult.powerHeadroomMw !== null && unifiedResult.powerHeadroomMw > 0}
            />
          </div>

          {/* Optimality / Solver Proof Claim Callout */}
          <div className="rounded-lg border border-line/80 bg-slate-900/50 p-3 text-xs">
            <div className="flex items-center gap-2">
              <Info size={15} className="text-accent shrink-0" />
              <span className="font-semibold text-slate-200">Solver Status: </span>
              <span className="text-slate-300">{unifiedResult.optimalityClaim}</span>
            </div>
          </div>

          {/* Controller Allocation Badges */}
          {unifiedResult.isFeasible && Object.keys(unifiedResult.controllerAllocations).length > 0 ? (
            <div className="rounded-lg border border-line/70 bg-slate-900/40 p-3">
              <div className="flex items-center gap-2 text-xs text-slate-400 mb-2">
                <Cpu size={14} className="text-slate-400" />
                <span className="font-semibold uppercase tracking-wider text-slate-300">
                  Controller Session Allocations (C ≤ 1 per session):
                </span>
              </div>
              <div className="flex flex-wrap gap-2">
                {Object.entries(unifiedResult.controllerAllocations).map(([ctrl, cnt]) => (
                  <span
                    key={ctrl}
                    className="inline-flex items-center gap-1.5 rounded-md border border-line bg-slate-800/80 px-2.5 py-1 text-xs font-mono"
                  >
                    <span className="text-slate-300">{ctrl}:</span>
                    <span className="text-accent font-bold">{cnt} sessions</span>
                  </span>
                ))}
              </div>
            </div>
          ) : null}
          {/* Power Supply Headroom Table */}
          {unifiedResult.isFeasible && supplyHeadroomRows.length > 0 ? (
            <SupplyPowerHeadroomTable
              rows={supplyHeadroomRows}
              powerMode={unifiedResult.powerLimitMode}
            />
          ) : null}
        </section>
      ) : null}

      {showCharts && !loading && unifiedResult ? (
        <ScheduleVisualizationPanel
          comparison={unifiedResult.comparison}
          schedule={unifiedResult.schedule}
          algorithmCode={unifiedResult.algorithmCode}
          powerLimitMw={unifiedResult.powerLimitMw ?? unifiedResult.peakPowerMw}
          executionMode={unifiedResult.isAutoMode ? "auto" : "single"}
          resultKey={`${unifiedResult.isAutoMode ? "auto" : "single"}|${unifiedResult.powerLimitMw}|${unifiedResult.algorithmCode}|${unifiedResult.totalMakespanMs}|${unifiedResult.sessionCount}|${unifiedResult.peakPowerMw}`}
        />
      ) : null}

      {/* Schedule Sessions Grid */}
      {hasOptimized && canonicalSessions.length > 0 ? (
        <section className="space-y-4" data-testid="recommended-schedule-sessions">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
                {unifiedResult?.isAutoMode
                  ? `Recommended Schedule Sessions (${unifiedResult.algorithmCode})`
                  : `Schedule Sessions Breakdown (${unifiedResult?.algorithmCode})`}
              </h2>
              <p className="mt-1 text-xs text-slate-400">
                Inspect per-session concurrency, duration, domain powers and remaining headroom. Click a session for resource breakdown.
              </p>
            </div>
          </div>

          {/* Sessions Grid */}
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-4" data-testid="session-cards-grid">
            {canonicalSessions.map((entry) => {
              const sess = entry.session;
              const isSelected = detailSessionIndex === entry.rawSessionIndex;
              return (
                <div
                  key={entry.rawSessionIndex}
                  data-testid={`session-card-${entry.sessionNumber}`}
                  onClick={() => setDetailSessionIndex(isSelected ? null : entry.rawSessionIndex)}
                  className={`cursor-pointer rounded-xl border p-4 transition-all ${
                    isSelected
                      ? "border-accent bg-accent/15 shadow-[inset_0_0_0_1px_rgba(107,193,242,0.3)]"
                      : "border-line bg-panel hover:border-slate-500"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-sm font-bold text-accent">
                      Session {entry.sessionNumber}
                    </span>
                    <span className="rounded bg-slate-800 px-2 py-0.5 text-xs font-mono text-slate-300">
                      {formatDuration(sess.duration_ms, "ms")}
                    </span>
                  </div>

                  <div className="mt-3 space-y-1.5 text-xs">
                    <div className="flex justify-between text-slate-400">
                      <span>Memories:</span>
                      <span className="font-mono text-slate-200">{sess.memory_ids.length}</span>
                    </div>
                    <div className="flex justify-between text-slate-400">
                      <span>Controllers:</span>
                      <span className="font-mono text-slate-200">{sess.controller_ids.length}</span>
                    </div>
                    <div className="flex justify-between text-slate-400">
                      <span>Total Power:</span>
                      <span className="font-mono text-slate-200">{sess.total_power_mw.toFixed(2)} mW</span>
                    </div>
                    {sess.global_headroom_mw !== null && sess.global_headroom_mw !== undefined ? (
                      <div className="flex justify-between text-slate-400">
                        <span>Global Headroom:</span>
                        <span className="font-mono text-emerald-400">
                          +{sess.global_headroom_mw.toFixed(2)} mW
                        </span>
                      </div>
                    ) : null}
                  </div>

                  <div className="mt-3 border-t border-line/60 pt-2 text-[11px] text-slate-400">
                    <div className="flex flex-wrap gap-1">
                      {sess.memory_ids.map((m) => (
                        <span key={m} className="rounded bg-slate-800/80 px-1 py-0.5 font-mono text-[10px]">
                          {m}
                        </span>
                      ))}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Drilldown Table for Selected Session */}
          {selectedSessionEntry ? (
            <SessionDrilldown
              session={selectedSessionEntry.session}
              sessionNumber={selectedSessionEntry.sessionNumber}
              scenario={scenarioConfig}
            />
          ) : null}
        </section>
      ) : null}

      {/* Comparison Section */}
      {hasOptimized && unifiedResult ? (
        unifiedResult.isAutoMode && activeComparison && activeComparison.algorithms.length > 0 ? (
          <section className="space-y-3">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
                  Algorithm Comparison Matrix (
                  {unifiedResult.powerLimitMw !== null
                    ? `${unifiedResult.powerLimitMw.toFixed(1)} mW`
                    : "Per-Controller Limits"}
                  )
                </h2>
                <p className="mt-0.5 text-xs text-slate-400">
                  Evaluates exact CP-SAT against deterministic heuristic alternatives. The lowest-makespan valid schedule is recommended.
                </p>
              </div>
              <span className="text-xs text-slate-400 font-mono">
                Serial Baseline: {formatDuration(activeComparison.serial_baseline_ms, "ms")}
              </span>
            </div>

            <ComparisonMatrix
              comparison={activeComparison}
              tiedBestAlgorithms={unifiedResult.tiedBestAlgorithms}
              expandedAlgorithm={expandedComparisonAlgorithm}
              onToggleAlgorithm={(algorithm) =>
                setExpandedComparisonAlgorithm((current) => (current === algorithm ? null : algorithm))
              }
            />
          </section>
        ) : (
          <section className="rounded-xl border border-line bg-panel p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="text-sm font-semibold text-slate-200">
                  Alternative Algorithm Comparison
                </h3>
                <p className="mt-1 text-xs text-slate-400 max-w-xl leading-relaxed">
                  Currently displaying direct execution results for <strong>{unifiedResult.algorithmName}</strong>.
                  To evaluate CP-SAT and all deterministic heuristics concurrently and see a side-by-side comparison table, run in Auto mode.
                </p>
              </div>
              <button
                onClick={() => {
                  setSelectedAlgorithm("auto");
                  void handleOptimize("auto");
                }}
                className="inline-flex items-center gap-1.5 rounded-lg border border-accent/40 bg-accent/15 px-3.5 py-1.5 text-xs font-semibold text-accent hover:bg-accent/25 transition-colors"
              >
                <Sparkles size={14} />
                <span>Run Auto Comparison Matrix</span>
              </button>
            </div>
          </section>
        )
      ) : null}

      {/* Separate Opt-In Cycle-Level Power Analysis (Phase 6) */}
      <CyclePowerAnalysisSection
        completedSchedule={unifiedResult?.isFeasible ? unifiedResult.schedule : null}
        completedPowerLimitMw={unifiedResult?.powerLimitMw ?? null}
        completedPowerLimitMode={unifiedResult?.powerLimitMode ?? powerLimitMode}
        isSchedulingRunning={loading}
        hasFeasibleSchedule={Boolean(hasOptimized && unifiedResult?.isFeasible && unifiedResult?.schedule)}
        scheduleRunId={scheduleRunId}
      />
    </div>
  );
}

const MAKESPAN_COMPARE_EPSILON_MS = 1e-5;

function validComparisonRows(rows: PMICComparisonItem[]): PMICComparisonItem[] {
  return rows.filter((row) => {
    const status = getAlgorithmComparisonResult(row);
    return (status === "OPTIMAL" || status === "FEASIBLE") && row.is_valid && row.makespan_ms > 0;
  });
}

function tiedBestIds(rows: PMICComparisonItem[], reported: string[]): string[] {
  if (reported.length > 0) {
    return reported;
  }
  const valid = validComparisonRows(rows);
  if (valid.length === 0) {
    return [];
  }
  const best = Math.min(...valid.map((row) => row.makespan_ms));
  return valid
    .filter((row) => Math.abs(row.makespan_ms - best) <= MAKESPAN_COMPARE_EPSILON_MS)
    .map((row) => row.algorithm);
}

function ComparisonMatrix({
  comparison,
  tiedBestAlgorithms,
  expandedAlgorithm,
  onToggleAlgorithm,
}: {
  comparison: PMICComparisonResponse;
  tiedBestAlgorithms: string[];
  expandedAlgorithm: string | null;
  onToggleAlgorithm: (algorithm: string) => void;
}) {
  const tiedIds = tiedBestIds(comparison.algorithms, tiedBestAlgorithms);
  const isTie = tiedIds.length > 1;

  return (
    <div className="space-y-3">
      {isTie ? (
        <div className="rounded-lg border border-line bg-slate-900/50 p-3 text-xs leading-relaxed text-slate-300">
          Multiple algorithms achieved the same minimum makespan. Their memory-to-session assignments differ, but the overall completion time is identical.
          {comparison.recommendation_reason ? (
            <span className="mt-1 block text-slate-400">{comparison.recommendation_reason}</span>
          ) : null}
        </div>
      ) : null}

      <div className="overflow-x-auto rounded-xl border border-line bg-panel">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-line bg-slate-900/50 text-[11px] uppercase tracking-wider text-slate-400">
            <tr>
              <th className="px-5 py-3.5 font-medium">Algorithm</th>
              <th className="px-4 py-3.5 font-medium">Type</th>
              <th className="px-4 py-3.5 font-medium">Makespan</th>
              <th className="px-4 py-3.5 font-medium">Sessions</th>
              <th className="px-4 py-3.5 font-medium">Time Saved</th>
              <th className="px-5 py-3.5 font-medium">Peak Session Power</th>
              <th className="px-4 py-3.5 font-medium">Schedule</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line/60">
            {comparison.algorithms.map((row) => {
              const status = getAlgorithmComparisonResult(row);
              const isCandidate = (status === "OPTIMAL" || status === "FEASIBLE") && row.is_valid && row.makespan_ms > 0;
              const sharesBest = isCandidate && tiedIds.includes(row.algorithm);
              const isUniqueWinner = sharesBest && !isTie;
              const expanded = expandedAlgorithm === row.algorithm;
              return (
                <Fragment key={row.algorithm}>
                  <tr
                    className={`transition-colors ${
                      sharesBest ? "bg-accent/10 text-slate-100" : "text-slate-300 hover:bg-slate-800/40"
                    }`}
                  >
                    <td className="px-5 py-3.5 font-medium">
                      <div className="flex items-center gap-2">
                        <span>{row.algorithm_code}</span>
                        {isUniqueWinner ? (
                          <span className="rounded border border-accent/40 bg-accent/20 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-accent">
                            WINNER
                          </span>
                        ) : null}
                        {sharesBest && isTie ? (
                          <span className="rounded border border-slate-500/50 bg-slate-800 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-slate-200">
                            TIED BEST
                          </span>
                        ) : null}
                      </div>
                    </td>
                    <td className="px-4 py-3.5 text-xs capitalize text-slate-400">{row.algorithm_type.replace(/_/g, " ")}</td>
                    <td className="px-4 py-3.5 font-mono">{row.makespan_ms > 0 ? formatDuration(row.makespan_ms, "ms") : "—"}</td>
                    <td className="px-4 py-3.5">{row.session_count > 0 ? row.session_count : "—"}</td>
                    <td className="px-4 py-3.5">
                      {row.time_savings_vs_serial_pct > 0 ? `${row.time_savings_vs_serial_pct.toFixed(1)}%` : "0.0%"}
                    </td>
                    <td className="px-5 py-3.5 font-mono">{row.peak_power_mw > 0 ? `${row.peak_power_mw.toFixed(2)} mW` : "—"}</td>
                    <td className="px-4 py-3.5">
                      <button
                        type="button"
                        onClick={() => onToggleAlgorithm(row.algorithm)}
                        disabled={(row.sessions ?? []).length === 0}
                        className="rounded border border-line px-2 py-1 text-[11px] text-slate-300 hover:border-slate-500 disabled:cursor-not-allowed disabled:opacity-40"
                      >
                        {expanded ? "Hide" : "View"}
                      </button>
                    </td>
                  </tr>
                  {expanded ? (
                    <tr key={`${row.algorithm}-detail`} className="bg-slate-950/40">
                      <td colSpan={7} className="px-5 py-4">
                        <AlgorithmScheduleDetail row={row} />
                      </td>
                    </tr>
                  ) : null}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function AlgorithmScheduleDetail({ row }: { row: PMICComparisonItem }) {
  const sessions = canonicalizeScheduleSessions(row.sessions);
  const solverApplies = row.solver_status !== "NOT_APPLICABLE";
  return (
    <div className="space-y-3">
      <div className="text-xs text-slate-400">
        {solverApplies ? (
          <span>
            Solver status: <span className="font-mono text-slate-200">{row.solver_status}</span>
            {" · "}
            Solver time: <span className="font-mono text-slate-200">{formatDuration(row.optimization_runtime_s, "s")}</span>
            {" · "}
            Objective value: <span className="font-mono text-slate-200">{formatDuration(row.makespan_ms, "ms")}</span>
            <span className="text-slate-500"> (reported makespan)</span>
          </span>
        ) : (
          <span>Solver metadata is not applicable for this algorithm.</span>
        )}
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="text-[11px] uppercase tracking-wider text-slate-500">
            <tr>
              <th className="py-2 pr-3 font-medium">Order</th>
              <th className="py-2 pr-3 font-medium">Session</th>
              <th className="py-2 pr-3 font-medium">Memory blocks</th>
              <th className="py-2 pr-3 font-medium">Memory durations</th>
              <th className="py-2 pr-3 font-medium">Session power</th>
              <th className="py-2 font-medium">Session duration</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line/50 text-slate-300">
            {sessions.map((entry, index) => {
              const session = entry.session;
              return (
                <tr key={`${row.algorithm}-${entry.rawSessionIndex}`}>
                  <td className="py-2 pr-3 font-mono">{index + 1}</td>
                  <td className="py-2 pr-3 font-mono">S{entry.sessionNumber}</td>
                  <td className="py-2 pr-3 font-mono">{session.memory_ids.join(", ")}</td>
                  <td className="py-2 pr-3 font-mono">
                    {(session.memory_durations_us ?? []).length > 0
                      ? (session.memory_durations_us ?? []).map((duration) => formatDuration(duration, "us")).join(", ")
                      : "Unavailable"}
                  </td>
                  <td className="py-2 pr-3 font-mono">{session.total_power_mw.toFixed(2)} mW</td>
                  <td className="py-2 font-mono">{formatDuration(session.duration_ms, "ms")}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function SessionDrilldown({
  session,
  sessionNumber,
  scenario,
}: {
  session: PMICSessionResponse;
  sessionNumber: number;
  scenario: PMICScenarioConfigResponse | null;
}) {
  return (
    <div className="rounded-xl border border-accent/40 bg-panel p-5 space-y-4" data-testid="session-drilldown">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="text-sm font-semibold text-white">
          Session {sessionNumber} Detailed Resource Breakdown
        </h3>
        <div className="flex items-center gap-4 text-xs font-mono">
          <span>Duration: {formatDuration(session.duration_ms, "ms")}</span>
          <span>Power: {session.total_power_mw.toFixed(2)} mW</span>
        </div>
      </div>

      {/* Domain Power vs Caps */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        {Object.entries(session.domain_power_mw).map(([dom, pwr]) => {
          const cap = scenario?.domain_power_caps_mw[dom] ?? 0;
          const headroom = session.domain_headroom_mw[dom] ?? 0;
          return (
            <div key={dom} className="rounded-lg border border-line bg-slate-900/60 p-3 text-xs">
              <span className="font-mono font-semibold text-slate-300">{dom}</span>
              <div className="mt-2 flex justify-between text-slate-400">
                <span>Power:</span>
                <span className="font-mono text-white">{pwr.toFixed(2)} mW</span>
              </div>
              <div className="flex justify-between text-slate-400">
                <span>Domain Cap:</span>
                <span className="font-mono text-slate-300">{cap.toFixed(2)} mW</span>
              </div>
              <div className="flex justify-between text-slate-400">
                <span>Headroom:</span>
                <span className="font-mono text-emerald-400">+{headroom.toFixed(2)} mW</span>
              </div>
            </div>
          );
        })}
      </div>

      {/* Memory Details Table */}
      <div className="overflow-x-auto rounded-lg border border-line/60">
        <table className="w-full text-left text-xs font-mono">
          <thead className="border-b border-line bg-slate-900/60 text-slate-400">
            <tr>
              <th className="px-3 py-2">Memory ID</th>
              <th className="px-3 py-2">Controller ID</th>
              <th className="px-3 py-2">Power Domain</th>
              <th className="px-3 py-2">Duration</th>
              <th className="px-3 py-2">Power (mW)</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line/40 text-slate-300">
            {session.memory_ids.map((memId, idx) => {
              const ctrlId = session.controller_ids[idx] ?? "—";
              const domain = session.power_domains[idx] ?? "—";
              const durUs = session.memory_durations_us?.[idx] ?? session.duration_us;
              const pwrMw = session.memory_powers_mw?.[idx] != null ? session.memory_powers_mw[idx] : null;
              return (
                <tr key={memId}>
                  <td className="px-3 py-2 font-semibold text-accent">{memId}</td>
                  <td className="px-3 py-2">{ctrlId}</td>
                  <td className="px-3 py-2">{domain}</td>
                  <td className="px-3 py-2">{formatDuration(durUs, "us")}</td>
                  <td className="px-3 py-2 font-mono">
                    {pwrMw !== null ? `${pwrMw.toFixed(2)} mW` : "—"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function KpiCard({
  label,
  value,
  subtext,
  highlight = false,
  isError = false,
}: {
  label: string;
  value: string;
  subtext: string;
  highlight?: boolean;
  isError?: boolean;
}) {
  return (
    <div
      className={`rounded-xl border p-3.5 transition-colors ${
        isError
          ? "border-red-500/40 bg-red-500/10 text-red-300"
          : highlight
          ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
          : "border-line bg-panel text-slate-100"
      }`}
    >
      <p className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">{label}</p>
      <p className="mt-1 text-lg font-bold font-mono text-white">{value}</p>
      <p className="mt-0.5 text-[11px] text-slate-400">{subtext}</p>
    </div>
  );
}
