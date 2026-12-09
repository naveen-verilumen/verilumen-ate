import type { AnalysisStatus, DataQualityState } from "../services/yieldImprovementViewModel";

const STATUS_CLASS: Record<string, string> = {
  COMPLETE: "bg-[var(--green-dim)] text-[var(--green)] border-[var(--green)]/30",
  HEALTHY: "bg-[var(--green-dim)] text-[var(--green)] border-[var(--green)]/30",
  SIGNAL: "bg-[var(--green-dim)] text-[var(--green)] border-[var(--green)]/30",
  AVAILABLE: "bg-[var(--green-dim)] text-[var(--green)] border-[var(--green)]/30",
  MONITOR: "bg-[var(--amber-dim)] text-[var(--amber)] border-[var(--amber)]/30",
  REVIEW: "bg-[var(--amber-dim)] text-[var(--amber)] border-[var(--amber)]/30",
  WARNING: "bg-[var(--amber-dim)] text-[var(--amber)] border-[var(--amber)]/30",
  PARTIAL: "bg-[var(--amber-dim)] text-[var(--amber)] border-[var(--amber)]/30",
  NEEDS_MORE_DATA: "bg-[var(--amber-dim)] text-[var(--amber)] border-[var(--amber)]/30",
  NO_CONFIDENT_HYPOTHESIS: "bg-[var(--amber-dim)] text-[var(--amber)] border-[var(--amber)]/30",
  ML_DEGRADED: "bg-[var(--amber-dim)] text-[var(--amber)] border-[var(--amber)]/30",
  DEGRADED: "bg-[var(--red-dim)] text-[var(--red)] border-[var(--red)]/30",
  NEEDS_RETRAINING: "bg-[var(--red-dim)] text-[var(--red)] border-[var(--red)]/30",
  INSUFFICIENT_DATA: "bg-[var(--red-dim)] text-[var(--red)] border-[var(--red)]/30",
  REJECTED: "bg-[var(--red-dim)] text-[var(--red)] border-[var(--red)]/30",
  FORBIDDEN: "bg-white/[0.04] text-[var(--muted)] border-[var(--line-bright)]",
  UNAVAILABLE: "bg-white/[0.04] text-[var(--muted)] border-[var(--line)]",
  UNCONFIRMED: "bg-white/[0.04] text-[var(--muted)] border-[var(--line-bright)]",
  NO_SIGNAL: "bg-white/[0.04] text-[var(--muted)] border-[var(--line)]",
  STRONG_EVIDENCE: "bg-[var(--green-dim)] text-[var(--green)] border-[var(--green)]/30",
  MODERATE_EVIDENCE: "bg-[var(--amber-dim)] text-[var(--amber)] border-[var(--amber)]/30",
  WEAK_EVIDENCE: "bg-white/[0.04] text-[var(--text-soft)] border-[var(--line-bright)]",
  INSUFFICIENT_EVIDENCE: "bg-white/[0.04] text-[var(--muted)] border-[var(--line)]",
  INVESTIGATION_CANDIDATE_ONLY: "bg-[var(--cyan-dim)] text-[var(--cyan)] border-[var(--cyan)]/30",
  NO_THRESHOLD_ESTABLISHED: "bg-white/[0.04] text-[var(--muted)] border-[var(--line)]",
  EVALUATED: "bg-[var(--green-dim)] text-[var(--green)] border-[var(--green)]/30",
  INSUFFICIENT_TRAIN_DATA: "bg-[var(--amber-dim)] text-[var(--amber)] border-[var(--amber)]/30",
  NO_HELD_OUT_TARGET_FAILURES: "bg-white/[0.04] text-[var(--muted)] border-[var(--line)]",
  NOT_EVALUATED: "bg-white/[0.04] text-[var(--muted-2)] border-[var(--line)]",
};

interface Props {
  value: string | AnalysisStatus | DataQualityState;
}

export function StatusBadge({ value }: Props) {
  const cls = STATUS_CLASS[value] ?? "bg-white/[0.04] text-[var(--text-soft)] border-[var(--line)]";
  return (
    <span className={`inline-flex items-center rounded border px-2 py-0.5 font-mono text-xs font-medium tracking-wide ${cls}`}>
      {value}
    </span>
  );
}
