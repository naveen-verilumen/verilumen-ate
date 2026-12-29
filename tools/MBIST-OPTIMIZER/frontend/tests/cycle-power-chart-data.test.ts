import { test } from "vitest";
import assert from "node:assert/strict";
import { buildSessionGroupedPowerTimeline } from "../src/features/scheduling/cycle_power/cyclePowerChartData.ts";
import type { AggregatedCycleInterval } from "../src/types/pmicCyclePower.ts";
import type { PMICSessionResponse } from "../src/types/pmicScheduling.ts";

test("cycle power chart data", () => {
  function makeInterval(
    interval_index: number,
    session_index: number,
    start_us: number,
    end_us: number,
    active_power_mw: number,
    idle_leakage_power_mw: number,
  ): AggregatedCycleInterval {
    const duration_us = end_us - start_us;
    const total_power_mw = active_power_mw + idle_leakage_power_mw;
    return {
      interval_index,
      session_index,
      start_us,
      end_us,
      duration_us,
      aligned_start_tick: Math.round(start_us * 100),
      aligned_end_tick: Math.round(end_us * 100),
      aligned_tick_count: Math.round(duration_us * 100),
      active_power_mw,
      idle_leakage_power_mw,
      total_power_mw,
      active_current_ma: active_power_mw / 1.2,
      total_current_ma: total_power_mw / 1.2,
      per_memory_power_mw: {},
      per_controller_power_mw: {},
      per_domain_power_mw: {},
      active_cycle_snapshots: [],
    };
  }

  const scheduleSessions: PMICSessionResponse[] = [
    {
      session_index: 0,
      memory_ids: ["MEM_A", "MEM_B"],
      controller_ids: ["CTRL_0", "CTRL_1"],
      power_domains: ["VDD_CORE", "VDD_CORE"],
      duration_ms: 1.0,
      duration_us: 1000.0,
      total_power_mw: 9.0,
      domain_power_mw: { VDD_CORE: 9.0 },
      domain_headroom_mw: { VDD_CORE: 41.0 },
    },
    {
      session_index: 1,
      memory_ids: ["MEM_C"],
      controller_ids: ["CTRL_2"],
      power_domains: ["VDD_AON"],
      duration_ms: 0.5,
      duration_us: 500.0,
      total_power_mw: 3.0,
      domain_power_mw: { VDD_AON: 3.0 },
      domain_headroom_mw: { VDD_AON: 22.0 },
    },
  ];

  // Session 0 has two intra-session sub-intervals (MEM_A finishes at 400 us, MEM_B finishes at 1000 us)
  const intervals: AggregatedCycleInterval[] = [
    makeInterval(0, 0, 0, 400, 9.0, 0.7),
    makeInterval(1, 0, 400, 1000, 4.5, 0.75),
    makeInterval(2, 1, 1000, 1500, 3.0, 0.78),
  ];

  const grouped = buildSessionGroupedPowerTimeline(intervals, scheduleSessions);

  // 1. Grouped by actual session index
  assert.equal(grouped.sessionGroups.length, 2);
  assert.equal(grouped.sessionGroups[0].sessionLabel, "Session 1");
  assert.equal(grouped.sessionGroups[1].sessionLabel, "Session 2");

  // 2. Session boundaries align 1:1 with scheduling timeline
  assert.equal(grouped.sessionGroups[0].startUs, 0);
  assert.equal(grouped.sessionGroups[0].endUs, 1000);
  assert.equal(grouped.sessionGroups[1].startUs, 1000);
  assert.equal(grouped.sessionGroups[1].endUs, 1500);
  assert.equal(grouped.totalMakespanUs, 1500);

  // 3. Intra-session power changes preserved as sub-intervals within Session 1
  assert.equal(grouped.sessionGroups[0].subIntervals.length, 2);
  assert.equal(grouped.sessionGroups[0].subIntervals[0].totalPowerMw, 9.7);
  assert.equal(grouped.sessionGroups[0].subIntervals[1].totalPowerMw, 5.25);
  assert.equal(grouped.sessionGroups[0].subIntervals[0].subIntervalNumber, 1);
  assert.equal(grouped.sessionGroups[0].subIntervals[0].subIntervalCount, 2);
  assert.equal(grouped.sessionGroups[0].subIntervals[1].subIntervalNumber, 2);
  assert.equal(grouped.sessionGroups[0].peakTotalPowerMw, 9.7);

  // Time-weighted average within Session 1: (9.7 * 400 + 5.25 * 600) / 1000 = 7.03
  assert.ok(Math.abs(grouped.sessionGroups[0].avgTotalPowerMw - 7.03) < 1e-4);

  // 4. Original raw intervals preserved inside parent session for intra-session inspection
  assert.equal(grouped.sessionGroups[0].rawIntervals.length, 2);
  assert.equal(grouped.sessionGroups[0].peakSubIntervalPos, 0);
  assert.equal(grouped.sessionGroups[0].rawIntervals[0].start_us, 0);
  assert.equal(grouped.sessionGroups[0].rawIntervals[1].start_us, 400);
  assert.equal(grouped.sessionGroups[1].rawIntervals.length, 1);
  assert.equal(grouped.sessionGroups[1].rawIntervals[0].start_us, 1000);
  assert.equal(grouped.sessionGroups[1].rawIntervals[0].end_us, 1500);

  // 5. Non-zero-based and gapped backend session_index values display consecutively from Session 1
  const nonZeroSchedule: PMICSessionResponse[] = [
    { ...scheduleSessions[0], session_index: 1, duration_us: 600.0, duration_ms: 0.6 },
    { ...scheduleSessions[1], session_index: 3, duration_us: 400.0, duration_ms: 0.4 },
    { ...scheduleSessions[1], session_index: 7, duration_us: 200.0, duration_ms: 0.2 },
  ];
  const nonZeroIntervals: AggregatedCycleInterval[] = [
    makeInterval(0, 1, 0, 600, 9.0, 0.7),
    makeInterval(1, 3, 600, 1000, 4.5, 0.75),
    makeInterval(2, 7, 1000, 1200, 3.0, 0.78),
  ];
  const nonZeroGrouped = buildSessionGroupedPowerTimeline(nonZeroIntervals, nonZeroSchedule);
  assert.equal(nonZeroGrouped.sessionGroups.length, 3);
  assert.deepEqual(
    nonZeroGrouped.sessionGroups.map((g) => g.sessionLabel),
    ["Session 1", "Session 2", "Session 3"],
  );
  assert.deepEqual(
    nonZeroGrouped.sessionGroups.map((g) => g.sessionNumber),
    [1, 2, 3],
  );
  // Original backend session_index preserved internally for traceability
  assert.deepEqual(
    nonZeroGrouped.sessionGroups.map((g) => g.sessionIndex),
    [1, 3, 7],
  );
  assert.equal(nonZeroGrouped.sessionGroups[0].startUs, 0);
  assert.equal(nonZeroGrouped.sessionGroups[1].startUs, 600);
  assert.equal(nonZeroGrouped.sessionGroups[2].startUs, 1000);

  // 6. Global Cycle continuity across sessions vs Memory-Local Cycle mapping
  assert.equal(grouped.sessionGroups[0].rawIntervals[0].aligned_start_tick, 0);
  assert.equal(grouped.sessionGroups[0].rawIntervals[0].aligned_end_tick, 40000);
  assert.equal(grouped.sessionGroups[0].rawIntervals[1].aligned_start_tick, 40000);
  assert.equal(grouped.sessionGroups[0].rawIntervals[1].aligned_end_tick, 100000);
  // Session 2 continues seamlessly at 100000 without resetting to 0
  assert.equal(grouped.sessionGroups[1].rawIntervals[0].aligned_start_tick, 100000);
  assert.equal(grouped.sessionGroups[1].rawIntervals[0].aligned_end_tick, 150000);
});
