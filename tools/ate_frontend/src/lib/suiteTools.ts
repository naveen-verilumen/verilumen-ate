import { CircuitBoard, Gauge, Sliders, Search, ListOrdered, Activity, Cpu, RotateCcw, FileCode, Clock, Timer, TrendingUp, ScanLine, Zap, type LucideIcon } from "lucide-react";
import type { AgentEmbedKey } from "./agentEmbedUrls";

type SuiteTool = {
  name: string;
  icon: LucideIcon;
  query: string;
  secondary?: { label: string; query: string };
};

export const suiteTools: Record<AgentEmbedKey, SuiteTool> = {
  dc_parametric: {
    name: "DC Parametric (B04)", icon: Gauge,
    query: "Summarize B04 DC parametric settling optimization, ground bounce risk, and saved test time",
  },
  load_board: {
    name: "Load Board Configurator", icon: CircuitBoard,
    query: "Summarize V93000 load board slot utilization, pin compatibility, and multi-site risks",
  },
  dtl: {
    name: "Dynamic Limits (DTL)", icon: Sliders,
    query: "Explain DTL recommendations and Cpk capability",
  },
  log_analyzer: {
    name: "Log Analyzer - Engineering", icon: Search,
    query: "Explain Log Analyzer - Engineering and adaptive scan pattern rankings",
    secondary: { label: "Lot Pattern Breakdown", query: "Summarize top failing scan patterns across wafer lots in Log Analyzer" },
  },
  stil_prioritization: {
    name: "Log Analyzer - Production", icon: ListOrdered,
    query: "Explain Log Analyzer - Production and how STIL prioritization orders patterns for earlier failure detection",
  },
  shmoo: {
    name: "M-BIST Shmoo", icon: Activity,
    query: "Explain the current Shmoo failure pattern, voltage boundary, and recommended Vdd/Freq",
    secondary: { label: "Cpk Guardbands", query: "Show SPC Cpk statistical guardbands and process capability for this Shmoo run" },
  },
  ra_advisor: {
    name: "RA Advisor", icon: Cpu,
    query: "Explain RA Advisor repair strategy for the current fail bitmap",
    secondary: { label: "Spare Feasibility", query: "Check spare budget feasibility and row/column allocation" },
  },
  retest: {
    name: "Retest Reduction", icon: RotateCcw,
    query: "Why did Retest recommend SKIP? Show feature attribution for failure event",
    secondary: { label: "Batch Cost Impact", query: "Calculate annualized tester cost savings from SKIP recommendations" },
  },
  stil: {
    name: "STIL Setup", icon: FileCode,
    query: "Optimize STIL timing setup and minimize clock skew with CUDA GBC",
    secondary: { label: "Clocks & Signals", query: "Analyze STIL test setup signals, clocks, and waveform tables" },
  },
  test_time: {
    name: "Vector Memory", icon: Clock,
    query: "Summarize STIL scan vector compression ratio and time savings",
  },
  yield: {
    name: "Yield Advisor", icon: TrendingUp,
    query: "Audit First Pass Yield and failure bin Pareto distribution",
    secondary: { label: "Yield Actions", query: "Show Yield Advisor recommendations and failing dies" },
  },
  mbist_optimizer: {
    name: "MBIST Optimizer", icon: Timer,
    query: "Explain power-aware MBIST memory scheduling and compare CP-SAT against heuristic makespan results",
    secondary: { label: "Cycle Power", query: "Summarize cycle-level power analysis, supply headroom, and active March operations for this schedule" },
  },
  scan_chain_diagnosis: {
    name: "Scan Chain Diagnosis", icon: ScanLine,
    query: "Summarize failing scan chains, suspected failing cells, chain breaks, and root-cause diagnosis findings",
    secondary: { label: "Shift vs Capture", query: "Compare shift vs capture failure modes and physical parameter correlations across failing chains" },
  },
  iddq_opt: {
    name: "IDDQ Optimizer (B03)", icon: Zap,
    query: "Summarize IDDQ settling time savings, escape risk, and hardware qualification results",
    secondary: { label: "Delta IDDQ", query: "Explain IDDQ vector reduction, dwell settling curves, and quiescent current limits" },
  },
};

export const toolKeys = Object.keys(suiteTools) as AgentEmbedKey[];

export function isTool(value: unknown): value is AgentEmbedKey {
  return typeof value === "string" && Object.prototype.hasOwnProperty.call(suiteTools, value);
}
