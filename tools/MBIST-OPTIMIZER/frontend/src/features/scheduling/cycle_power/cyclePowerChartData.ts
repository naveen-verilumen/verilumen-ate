import type { AggregatedCycleInterval } from "../../../types/pmicCyclePower";
import type { PMICSessionResponse } from "../../../types/pmicScheduling";

export interface SessionSubIntervalPoint {
  intervalIndex: number;
  sessionIndex: number;
  sessionNumber: number;
  sessionLabel: string;
  subIntervalNumber: number;
  subIntervalCount: number;
  startUs: number;
  endUs: number;
  startMs: number;
  endMs: number;
  durationUs: number;
  activePowerMw: number;
  leakagePowerMw: number;
  totalPowerMw: number;
  totalCurrentMa: number;
  sessionStartUs: number;
  sessionEndUs: number;
  sessionPeakTotalPowerMw: number;
  activeMemoryCount: number;
}

export interface SessionPowerGroup {
  sessionIndex: number;
  sessionNumber: number;
  sessionLabel: string;
  startUs: number;
  endUs: number;
  durationUs: number;
  peakTotalPowerMw: number;
  avgTotalPowerMw: number;
  peakSubIntervalPos: number;
  subIntervals: SessionSubIntervalPoint[];
  rawIntervals: AggregatedCycleInterval[];
}

export interface SessionGroupedPowerTimeline {
  sessionGroups: SessionPowerGroup[];
  chartPoints: SessionSubIntervalPoint[];
  totalMakespanUs: number;
}

/**
 * Group cycle-level power intervals by actual scheduling `session_index` while
 * preserving every intra-session sub-interval caused by early memory finishes.
 */
export function buildSessionGroupedPowerTimeline(
  intervals: readonly AggregatedCycleInterval[],
  scheduleSessions?: readonly PMICSessionResponse[] | null,
): SessionGroupedPowerTimeline {
  if (intervals.length === 0) {
    return { sessionGroups: [], chartPoints: [], totalMakespanUs: 0 };
  }

  // Compute expected session boundaries from the completed scheduling timeline when available
  const expectedSpans = new Map<number, { startUs: number; endUs: number }>();
  if (scheduleSessions && scheduleSessions.length > 0) {
    let cursorUs = 0;
    for (const sess of scheduleSessions) {
      const startUs = cursorUs;
      const endUs = startUs + sess.duration_us;
      expectedSpans.set(sess.session_index, { startUs, endUs });
      cursorUs = endUs;
    }
  }

  const bySession = new Map<number, AggregatedCycleInterval[]>();
  for (const iv of intervals) {
    const list = bySession.get(iv.session_index);
    if (list) {
      list.push(iv);
    } else {
      bySession.set(iv.session_index, [iv]);
    }
  }

  const sortedSessionIndices = [...bySession.keys()].sort((a, b) => a - b);
  const sessionGroups: SessionPowerGroup[] = [];
  const chartPoints: SessionSubIntervalPoint[] = [];

  sortedSessionIndices.forEach((sessionIndex, displayPos) => {
    const rawSubs = [...(bySession.get(sessionIndex) ?? [])].sort(
      (a, b) => a.start_us - b.start_us,
    );
    const expected = expectedSpans.get(sessionIndex);
    const sessionStartUs = expected ? expected.startUs : rawSubs[0].start_us;
    const sessionEndUs = expected ? expected.endUs : rawSubs[rawSubs.length - 1].end_us;
    const durationUs = Math.max(0, sessionEndUs - sessionStartUs);

    let peakTotalPowerMw = -1;
    let peakSubIntervalPos = 0;
    let energyMwUs = 0;
    let totalDurUs = 0;
    rawSubs.forEach((iv, idx) => {
      if (iv.total_power_mw > peakTotalPowerMw) {
        peakTotalPowerMw = iv.total_power_mw;
        peakSubIntervalPos = idx;
      }
      energyMwUs += iv.total_power_mw * iv.duration_us;
      totalDurUs += iv.duration_us;
    });
    if (peakTotalPowerMw < 0) {
      peakTotalPowerMw = 0;
    }
    const avgTotalPowerMw = totalDurUs > 0 ? energyMwUs / totalDurUs : 0;
    const sessionNumber = displayPos + 1;
    const sessionLabel = `Session ${sessionNumber}`;

    const subIntervals: SessionSubIntervalPoint[] = rawSubs.map((iv, idx) => ({
      intervalIndex: iv.interval_index,
      sessionIndex,
      sessionNumber,
      sessionLabel,
      subIntervalNumber: idx + 1,
      subIntervalCount: rawSubs.length,
      startUs: Number(iv.start_us.toFixed(4)),
      endUs: Number(iv.end_us.toFixed(4)),
      startMs: Number((iv.start_us / 1000).toFixed(5)),
      endMs: Number((iv.end_us / 1000).toFixed(5)),
      durationUs: Number(iv.duration_us.toFixed(4)),
      activePowerMw: Number(iv.active_power_mw.toFixed(4)),
      leakagePowerMw: Number(iv.idle_leakage_power_mw.toFixed(4)),
      totalPowerMw: Number(iv.total_power_mw.toFixed(4)),
      totalCurrentMa: Number(iv.total_current_ma.toFixed(4)),
      sessionStartUs: Number(sessionStartUs.toFixed(4)),
      sessionEndUs: Number(sessionEndUs.toFixed(4)),
      sessionPeakTotalPowerMw: Number(peakTotalPowerMw.toFixed(4)),
      activeMemoryCount: iv.active_cycle_snapshots.length,
    }));

    sessionGroups.push({
      sessionIndex,
      sessionNumber,
      sessionLabel,
      startUs: Number(sessionStartUs.toFixed(4)),
      endUs: Number(sessionEndUs.toFixed(4)),
      durationUs: Number(durationUs.toFixed(4)),
      peakTotalPowerMw: Number(peakTotalPowerMw.toFixed(4)),
      avgTotalPowerMw: Number(avgTotalPowerMw.toFixed(4)),
      peakSubIntervalPos,
      subIntervals,
      rawIntervals: rawSubs,
    });
    chartPoints.push(...subIntervals);
  });

  const lastPoint = chartPoints[chartPoints.length - 1];
  const totalMakespanUs = lastPoint ? lastPoint.endUs : 0;

  return { sessionGroups, chartPoints, totalMakespanUs };
}
