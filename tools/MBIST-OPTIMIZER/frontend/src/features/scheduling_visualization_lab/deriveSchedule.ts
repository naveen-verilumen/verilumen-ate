import type { PMICComparisonItem, PMICSessionResponse } from "../../types/pmicScheduling";

export type CanonicalSession = {
  sessionNumber: number;
  rawSessionIndex: number;
  session: PMICSessionResponse;
};

export function canonicalizeScheduleSessions(
  sessions: readonly PMICSessionResponse[] | null | undefined,
): CanonicalSession[] {
  if (!sessions || sessions.length === 0) return [];
  return [...sessions]
    .sort((a, b) => a.session_index - b.session_index)
    .map((session, index) => ({
      sessionNumber: index + 1,
      rawSessionIndex: session.session_index,
      session,
    }));
}

export type MemoryInterval = {
  id: string;
  memoryId: string;
  controllerId: string;
  domain: string;
  sessionIndex: number;
  sessionNumber: number;
  rawSessionIndex: number;
  startMs: number;
  endMs: number;
  durationMs: number;
  powerMw: number;
};

export type SessionSpan = {
  sessionIndex: number;
  sessionNumber: number;
  rawSessionIndex: number;
  startMs: number;
  endMs: number;
  durationMs: number;
  totalPowerMw: number;
  globalHeadroomMw: number | null;
  memoryIds: string[];
};

export type ControllerPeriod = {
  startMs: number;
  endMs: number;
  kind: "busy" | "idle";
  memoryId?: string;
  sessionIndex?: number;
  sessionNumber?: number;
  powerMw?: number;
};

export type ControllerRow = {
  controllerId: string;
  busyMs: number;
  idleMs: number;
  utilization: number;
  overlap: boolean;
  periods: ControllerPeriod[];
};

export type PowerSample = {
  startMs: number;
  endMs: number;
  totalMw: number;
  byController: Record<string, number>;
  aboveCap: boolean;
};

export type DerivedView = {
  intervals: MemoryInterval[];
  sessions: SessionSpan[];
  controllers: ControllerRow[];
  powerSamples: PowerSample[];
  derivedMakespanMs: number;
  reportedMakespanMs: number;
  axisEndMs: number;
  peakDerivedMw: number;
  notes: string[];
  alignmentComplete: boolean;
};

const EPS = 1e-6;

const CONTROLLER_ORDER = ["CTRL_SRAM_0", "CTRL_SRAM_1", "CTRL_SEQ_0", "CTRL_ANA_0"];

export function deriveSchedule(item: PMICComparisonItem, powerCapMw: number | null): DerivedView {
  const notes: string[] = [];
  const sessionsIn = canonicalizeScheduleSessions(item.sessions);
  let cursor = 0;
  const intervals: MemoryInterval[] = [];
  const sessions: SessionSpan[] = [];
  let alignmentComplete = true;

  if (sessionsIn.length === 0) {
    notes.push("This algorithm returned no sessions.");
  }

  for (const entry of sessionsIn) {
    const { session, sessionNumber, rawSessionIndex } = entry;
    const start = cursor;
    if (!isAligned(session)) {
      alignmentComplete = false;
      notes.push(
        `Session ${sessionNumber} does not align memory, controller, duration, and power lists. Those memories are left off the charts.`,
      );
    } else {
      session.memory_ids.forEach((memoryId, index) => {
        const durationMs = session.memory_durations_us[index] / 1000;
        intervals.push({
          id: `${sessionNumber}:${memoryId}`,
          memoryId,
          controllerId: session.controller_ids[index],
          domain: session.power_domains[index],
          sessionIndex: sessionNumber,
          sessionNumber,
          rawSessionIndex,
          startMs: start,
          endMs: start + durationMs,
          durationMs,
          powerMw: session.memory_powers_mw[index],
        });
      });
    }
    sessions.push({
      sessionIndex: sessionNumber,
      sessionNumber,
      rawSessionIndex,
      startMs: start,
      endMs: start + session.duration_ms,
      durationMs: session.duration_ms,
      totalPowerMw: session.total_power_mw,
      globalHeadroomMw: session.global_headroom_mw,
      memoryIds: [...session.memory_ids],
    });
    cursor += session.duration_ms;
  }

  if (sessionsIn.length > 0 && Math.abs(cursor - item.makespan_ms) > 0.001) {
    notes.push(
      `Summing session durations gives ${cursor.toFixed(5)} ms. The scheduler reported ${item.makespan_ms.toFixed(5)} ms.`,
    );
  }

  const axisEnd = Math.max(cursor, item.makespan_ms, 0);
  const controllers = buildControllers(intervals, axisEnd);
  const powerSamples = buildPower(intervals, axisEnd, powerCapMw);
  const peakDerivedMw = powerSamples.reduce((max, sample) => Math.max(max, sample.totalMw), 0);

  return {
    intervals,
    sessions,
    controllers,
    powerSamples,
    derivedMakespanMs: cursor,
    reportedMakespanMs: item.makespan_ms,
    axisEndMs: axisEnd,
    peakDerivedMw,
    notes,
    alignmentComplete,
  };
}

export function powerChartRows(samples: PowerSample[], controllerIds: string[]): Record<string, number>[] {
  const rows = samples.map((sample) => {
    const row: Record<string, number> = { t: roundMs(sample.startMs), total: sample.totalMw };
    for (const id of controllerIds) {
      row[id] = sample.byController[id] ?? 0;
    }
    return row;
  });
  const last = samples[samples.length - 1];
  if (last) {
    rows.push({ ...rows[rows.length - 1], t: roundMs(last.endMs) });
  }
  return rows;
}

function isAligned(session: PMICSessionResponse): session is PMICSessionResponse & {
  memory_powers_mw: number[];
  memory_durations_us: number[];
} {
  const count = session.memory_ids.length;
  return (
    count > 0 &&
    session.controller_ids.length === count &&
    session.power_domains.length === count &&
    session.memory_powers_mw != null &&
    session.memory_powers_mw.length === count &&
    session.memory_durations_us != null &&
    session.memory_durations_us.length === count
  );
}

function buildControllers(intervals: MemoryInterval[], axisEndMs: number): ControllerRow[] {
  const ids = [...new Set(intervals.map((item) => item.controllerId))].sort(compareControllers);
  return ids.map((controllerId) => {
    const owned = intervals
      .filter((item) => item.controllerId === controllerId)
      .sort((a, b) => a.startMs - b.startMs || a.endMs - b.endMs);
    const { busyMs, overlap } = mergedBusy(owned);
    const idleMs = Math.max(0, axisEndMs - busyMs);
    const periods: ControllerPeriod[] = [];
    let cursor = 0;
    for (const item of owned) {
      if (item.startMs > cursor + EPS) {
        periods.push({ startMs: cursor, endMs: item.startMs, kind: "idle" });
      }
      periods.push({
        startMs: item.startMs,
        endMs: item.endMs,
        kind: "busy",
        memoryId: item.memoryId,
        sessionIndex: item.sessionIndex,
        sessionNumber: item.sessionNumber,
        powerMw: item.powerMw,
      });
      cursor = Math.max(cursor, item.endMs);
    }
    if (axisEndMs > cursor + EPS) {
      periods.push({ startMs: cursor, endMs: axisEndMs, kind: "idle" });
    }
    return {
      controllerId,
      busyMs,
      idleMs,
      utilization: axisEndMs > EPS ? busyMs / axisEndMs : 0,
      overlap,
      periods,
    };
  });
}

function mergedBusy(intervals: MemoryInterval[]): { busyMs: number; overlap: boolean } {
  let busyMs = 0;
  let cursor = -Infinity;
  let overlap = false;
  for (const item of intervals) {
    if (item.startMs < cursor - EPS) overlap = true;
    const start = Math.max(item.startMs, cursor);
    if (item.endMs > start) busyMs += item.endMs - start;
    cursor = Math.max(cursor, item.endMs);
  }
  return { busyMs, overlap };
}

function buildPower(intervals: MemoryInterval[], axisEndMs: number, powerCapMw: number | null): PowerSample[] {
  if (axisEndMs <= EPS) return [];
  const times = new Set<number>([0, axisEndMs]);
  for (const item of intervals) {
    if (item.startMs >= -EPS && item.startMs <= axisEndMs + EPS) times.add(item.startMs);
    if (item.endMs >= -EPS && item.endMs <= axisEndMs + EPS) times.add(item.endMs);
  }
  const points = [...times].sort((a, b) => a - b);
  const samples: PowerSample[] = [];
  for (let index = 0; index < points.length - 1; index += 1) {
    const startMs = points[index];
    const endMs = points[index + 1];
    if (endMs - startMs <= EPS) continue;
    const mid = startMs + (endMs - startMs) / 2;
    const active = intervals.filter((item) => item.startMs <= mid + EPS && item.endMs > mid + EPS);
    const byController: Record<string, number> = {};
    let totalMw = 0;
    for (const item of active) {
      byController[item.controllerId] = (byController[item.controllerId] ?? 0) + item.powerMw;
      totalMw += item.powerMw;
    }
    samples.push({
      startMs,
      endMs,
      totalMw,
      byController,
      aboveCap: powerCapMw != null && totalMw > powerCapMw + 0.0005,
    });
  }
  return samples;
}

function compareControllers(left: string, right: string): number {
  const leftRank = CONTROLLER_ORDER.indexOf(left);
  const rightRank = CONTROLLER_ORDER.indexOf(right);
  if (leftRank === -1 && rightRank === -1) return left.localeCompare(right);
  if (leftRank === -1) return 1;
  if (rightRank === -1) return -1;
  return leftRank - rightRank;
}

function roundMs(value: number): number {
  return Math.round(value * 1e5) / 1e5;
}
