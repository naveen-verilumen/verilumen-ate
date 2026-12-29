import { useEffect, useMemo, useState } from "react";
import type {
  PMICComparisonItem,
  PMICComparisonResponse,
  PMICScheduleResponse,
} from "../../../types/pmicScheduling";
import { GanttChart, UtilizationHeatmap } from "../../scheduling_visualization_lab/LabCharts";
import { deriveSchedule, type MemoryInterval } from "../../scheduling_visualization_lab/deriveSchedule";
import { formatMs, formatMw } from "../../scheduling_visualization_lab/formatLab";
import { SelectedMemoryProfile } from "./SelectedMemoryProfile";

export function ScheduleVisualizationPanel({
  comparison,
  schedule,
  algorithmCode,
  powerLimitMw,
  resultKey,
  executionMode,
  tasks,
}: {
  comparison: PMICComparisonResponse | null;
  schedule: PMICScheduleResponse | null;
  algorithmCode: string;
  powerLimitMw: number;
  resultKey: string;
  executionMode: "auto" | "single";
  tasks?: readonly { task_id: string; parent_memory_id: string }[];
}) {
  const items = useMemo(
    () => chartItems(comparison, schedule, algorithmCode, executionMode),
    [comparison, schedule, algorithmCode, executionMode],
  );
  const powerCapMw = comparison?.scenario.global_power_cap_mw ?? powerLimitMw;
  const [selectedId, setSelectedId] = useState(items[0]?.algorithm ?? "cpsat");
  const [selectedInterval, setSelectedInterval] = useState<MemoryInterval | null>(null);
  const [profileOpen, setProfileOpen] = useState(false);

  useEffect(() => {
    const preferred =
      schedule?.algorithm ??
      comparison?.best_feasible_algorithm ??
      items.find((item) => (item.sessions?.length ?? 0) > 0)?.algorithm ??
      items[0]?.algorithm ??
      "cpsat";
    setSelectedId(preferred);
    setSelectedInterval(null);
    setProfileOpen(false);
  }, [resultKey, schedule?.algorithm, comparison?.best_feasible_algorithm, items]);

  const selectedItem = items.find((item) => item.algorithm === selectedId) ?? items[0] ?? null;
  const view = useMemo(
    () => (selectedItem ? deriveSchedule(selectedItem, powerCapMw) : null),
    [selectedItem, powerCapMw],
  );
  // Logical scheduling supplies task identity separately from session membership.
  const parentMemoryId = selectedInterval
    ? tasks?.find((task) => task.task_id === selectedInterval.memoryId)?.parent_memory_id
    : undefined;
  const profileMemoryId = parentMemoryId ?? selectedInterval?.memoryId;

  if (!view || !selectedItem) return null;

  return (
    <div className="space-y-4">
      <section className="rounded-xl border border-line bg-panel p-4 sm:p-5">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">Execution timeline</h2>
        <p className="mb-4 mt-1 max-w-3xl text-xs text-slate-400">
          Controller rows and memory bars from the scheduler sessions. Sessions run in order. Memories in one session start together. Select a memory bar to open its catalog profile. Selecting a comparison row below redraws this timeline and does not change the KPI cards.
        </p>
        <GanttChart
          view={view}
          selectedId={selectedInterval?.id ?? null}
          onSelect={(interval) => {
            setSelectedInterval(interval);
            setProfileOpen(true);
          }}
        />
        {selectedInterval ? (
          <div aria-label="Scheduled task details" className="mt-3 grid gap-2 rounded-lg bg-slate-900/60 p-3 text-[0.75rem] text-slate-300 sm:grid-cols-2 lg:grid-cols-4">
            <Field label="Memory" value={selectedInterval.memoryId} />
            <Field label="Controller" value={selectedInterval.controllerId} />
            <Field label="Session" value={String(selectedInterval.sessionNumber)} />
            <Field label="Start" value={formatMs(selectedInterval.startMs)} />
            <Field label="Completion" value={formatMs(selectedInterval.endMs)} />
            <Field label="Duration" value={formatMs(selectedInterval.durationMs)} />
            <Field label="Memory power" value={formatMw(selectedInterval.powerMw)} />
          </div>
        ) : null}
        {profileOpen && selectedInterval && profileMemoryId ? (
          <SelectedMemoryProfile
            key={`${selectedInterval.id}:${profileMemoryId}`}
            memoryId={profileMemoryId}
            taskId={selectedInterval.memoryId}
            isParent={parentMemoryId !== undefined}
            onDismiss={() => setProfileOpen(false)}
          />
        ) : null}
      </section>

      <section className="rounded-xl border border-line bg-panel p-4 sm:p-5">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">Controller utilization</h2>
        <p className="mb-4 mt-1 max-w-3xl text-xs text-slate-400">
          Busy time merges overlapping intervals. Utilization is busy time divided by the schedule length, shown to two decimal places.
        </p>
        <UtilizationHeatmap view={view} />
      </section>
    </div>
  );
}

function chartItems(
  comparison: PMICComparisonResponse | null,
  schedule: PMICScheduleResponse | null,
  algorithmCode: string,
  executionMode: "auto" | "single",
): PMICComparisonItem[] {
  if (executionMode === "auto" && comparison && comparison.algorithms.length > 0) {
    if (!schedule) return comparison.algorithms;
    return comparison.algorithms.map((item) =>
      item.algorithm === schedule.algorithm ? { ...item, sessions: schedule.sessions } : item,
    );
  }
  if (!schedule) return [];
  return [
    {
      algorithm: schedule.algorithm,
      algorithm_code: algorithmCode,
      algorithm_type: schedule.algorithm_type,
      makespan_ms: schedule.total_makespan_ms,
      makespan_us: schedule.total_makespan_us,
      session_count: schedule.session_count,
      peak_power_mw: schedule.peak_power_mw,
      time_savings_vs_serial_pct: schedule.time_savings_vs_serial_pct,
      feasibility_status: schedule.feasibility_status,
      solver_status: schedule.solver_status,
      rejection_reason: schedule.rejection_reason,
      is_valid: schedule.validation.is_valid,
      complete_coverage: schedule.validation.complete_coverage,
      controller_exclusivity_satisfied: schedule.validation.controller_exclusivity_satisfied,
      global_power_satisfied: schedule.validation.global_power_satisfied,
      domain_power_satisfied: schedule.validation.domain_power_satisfied,
      violations: schedule.validation.violations,
      optimization_runtime_s: schedule.optimization_runtime_s,
      sessions: schedule.sessions,
    },
  ];
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <div className="text-slate-500">{label}</div>
      <div className="font-mono text-slate-100">{value}</div>
    </div>
  );
}
