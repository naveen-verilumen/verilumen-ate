import assert from "node:assert/strict";
import { test } from "vitest";
import {
  canonicalizeScheduleSessions,
  deriveSchedule,
} from "../src/features/scheduling_visualization_lab/deriveSchedule.ts";
import type { PMICComparisonItem, PMICSessionResponse } from "../src/types/pmicScheduling.ts";

function makeSession(
  sessionIndex: number,
  memoryIds: string[],
  controllerIds: string[],
  durationMs: number,
): PMICSessionResponse {
  const perMemDurUs = memoryIds.map((_, idx) => Math.round((durationMs - idx * 0.1) * 1000));
  const perMemPowerMw = memoryIds.map(() => 2.5);
  return {
    session_index: sessionIndex,
    memory_ids: memoryIds,
    controller_ids: controllerIds,
    power_domains: controllerIds.map((c) => (c.includes("SRAM") ? "VDD_CORE" : "VDD_AON")),
    memory_powers_mw: perMemPowerMw,
    memory_durations_us: perMemDurUs,
    duration_ms: durationMs,
    duration_us: Math.round(durationMs * 1000),
    total_power_mw: Number((memoryIds.length * 2.5).toFixed(2)),
    global_headroom_mw: Number((11 - memoryIds.length * 2.5).toFixed(2)),
    domain_power_mw: { VDD_CORE: 5.0 },
    domain_headroom_mw: { VDD_CORE: 5.0 },
  };
}

function makeComparisonItem(sessions: PMICSessionResponse[]): PMICComparisonItem {
  const makespanMs = Number(sessions.reduce((acc, s) => acc + s.duration_ms, 0).toFixed(5));
  return {
    algorithm: "cpsat",
    algorithm_code: "CP-SAT",
    algorithm_type: "exact_optimizer",
    makespan_ms: makespanMs,
    makespan_us: Math.round(makespanMs * 1000),
    session_count: sessions.length,
    peak_power_mw: Math.max(...sessions.map((s) => s.total_power_mw), 0),
    time_savings_vs_serial_pct: 48.1,
    feasibility_status: "OPTIMAL",
    solver_status: "OPTIMAL",
    rejection_reason: null,
    is_valid: true,
    complete_coverage: true,
    controller_exclusivity_satisfied: true,
    global_power_satisfied: true,
    domain_power_satisfied: true,
    violations: [],
    optimization_runtime_s: 0.05,
    sessions,
  };
}

test("9-session schedule keeps Session 1 through Session 9 identically in canonical list and timeline", () => {
  const rawSessions = Array.from({ length: 9 }, (_, i) =>
    makeSession(
      i + 1,
      [`MEM_${i * 2 + 1}`, `MEM_${i * 2 + 2}`],
      ["CTRL_SRAM_0", "CTRL_SEQ_0"],
      i < 6 ? 3.60448 : 0.90112,
    ),
  );

  const canonical = canonicalizeScheduleSessions(rawSessions);
  assert.deepEqual(
    canonical.map((e) => e.sessionNumber),
    [1, 2, 3, 4, 5, 6, 7, 8, 9],
  );

  const derived = deriveSchedule(makeComparisonItem(rawSessions), 11.0);
  assert.equal(derived.sessions.length, 9);
  assert.deepEqual(
    derived.sessions.map((s) => s.sessionNumber),
    [1, 2, 3, 4, 5, 6, 7, 8, 9],
  );
  assert.equal(derived.intervals.length, 18);
  assert.deepEqual(
    [...new Set(derived.intervals.map((iv) => iv.sessionNumber))],
    [1, 2, 3, 4, 5, 6, 7, 8, 9],
  );
  assert.ok(Math.abs(derived.derivedMakespanMs - derived.reportedMakespanMs) < 1e-6);
  assert.equal(derived.sessions[0].startMs, 0);
  assert.ok(Math.abs(derived.sessions[8].endMs - derived.axisEndMs) < 1e-6);
});

test("arbitrary counts, 0-based, unsorted, and gapped session indices normalize to consecutive 1..N", () => {
  for (const count of [1, 3, 8, 12]) {
    const sessions = Array.from({ length: count }, (_, i) =>
      makeSession(i + 1, [`M_${i}`], ["CTRL_SRAM_0"], 1.5),
    );
    assert.deepEqual(
      canonicalizeScheduleSessions(sessions).map((e) => e.sessionNumber),
      Array.from({ length: count }, (_, i) => i + 1),
    );
    const derived = deriveSchedule(makeComparisonItem(sessions), 11.0);
    assert.equal(derived.sessions.length, count);
    assert.equal(derived.intervals.length, count);
  }

  // Zero-based, out-of-order, and gapped indices still produce contiguous 1..N without dropping entries
  const zeroBasedUnsorted = [
    makeSession(2, ["M2"], ["CTRL_ANA_0"], 2.0),
    makeSession(0, ["M0"], ["CTRL_SRAM_0"], 3.0),
    makeSession(5, ["M5"], ["CTRL_SEQ_0"], 1.0),
  ];
  const canonical = canonicalizeScheduleSessions(zeroBasedUnsorted);
  assert.deepEqual(
    canonical.map((e) => [e.sessionNumber, e.rawSessionIndex, e.session.memory_ids[0]]),
    [
      [1, 0, "M0"],
      [2, 2, "M2"],
      [3, 5, "M5"],
    ],
  );
  const derived = deriveSchedule(makeComparisonItem(zeroBasedUnsorted), 11.0);
  assert.deepEqual(
    derived.sessions.map((s) => [s.sessionNumber, s.startMs, s.endMs]),
    [
      [1, 0, 3.0],
      [2, 3.0, 5.0],
      [3, 5.0, 6.0],
    ],
  );
  assert.deepEqual(
    derived.intervals.map((iv) => [iv.sessionNumber, iv.memoryId, iv.controllerId]),
    [
      [1, "M0", "CTRL_SRAM_0"],
      [2, "M2", "CTRL_ANA_0"],
      [3, "M5", "CTRL_SEQ_0"],
    ],
  );
});
