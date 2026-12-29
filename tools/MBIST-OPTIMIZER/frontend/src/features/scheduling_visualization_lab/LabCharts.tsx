import { useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { VL_COLORS } from "@verilumen/ui/chartTheme";
import { CHART, tick, tooltipTheme } from "../dashboard/chartTheme";
import type { PMICComparisonItem } from "../../types/pmicScheduling";
import type { DerivedView, MemoryInterval } from "./deriveSchedule";
import { powerChartRows } from "./deriveSchedule";
import { controllerColor, formatMs, formatMw, formatPercent, sessionColor } from "./formatLab";

const DISPLAY_ORDER = ["cpsat", "first_fit_decreasing", "longest_processing_time", "first_fit", "serial"];

export function GanttChart({
  view,
  selectedId,
  onSelect,
}: {
  view: DerivedView;
  selectedId: string | null;
  onSelect: (interval: MemoryInterval) => void;
}) {
  const [hover, setHover] = useState<{ interval: MemoryInterval; x: number; y: number } | null>(null);
  const axis = view.axisEndMs;

  if (view.intervals.length === 0 || axis <= 0) {
    return <EmptyChart label="No execution intervals are available for this algorithm." />;
  }

  return (
    <div className="relative">
      <div className="mb-3 flex flex-wrap gap-2 text-[0.72rem] text-muted" data-testid="gantt-session-legend">
        {uniqueSessions(view).map((sessionIndex) => (
          <span key={sessionIndex} className="inline-flex items-center gap-1.5">
            <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: sessionColor(sessionIndex) }} />
            Session {sessionIndex}
          </span>
        ))}
      </div>
      <div className="space-y-2">
        {view.controllers.map((row) => (
          <div key={row.controllerId} className="grid grid-cols-1 items-center gap-2 sm:grid-cols-[9.5rem_1fr]">
            <div className="font-mono text-[0.75rem] text-slate-200">{row.controllerId}</div>
            <div className="relative h-10 rounded bg-field">
              {row.periods
                .filter((period) => period.kind === "busy")
                .map((period) => {
                  const interval = view.intervals.find(
                    (item) =>
                      item.controllerId === row.controllerId &&
                      item.memoryId === period.memoryId &&
                      item.sessionNumber === (period.sessionNumber ?? period.sessionIndex),
                  );
                  if (!interval) return null;
                  const selected = interval.id === selectedId;
                  return (
                    <button
                      key={interval.id}
                      type="button"
                      data-testid={`gantt-bar-${interval.sessionNumber}-${interval.memoryId}`}
                      className={`absolute top-1.5 h-7 rounded-sm text-left text-[0.68rem] font-medium text-ink ${
                        selected ? "ring-2 ring-live" : ""
                      }`}
                      style={{
                        left: `${(interval.startMs / axis) * 100}%`,
                        width: `${Math.max((interval.durationMs / axis) * 100, 0.6)}%`,
                        background: sessionColor(interval.sessionNumber),
                      }}
                      aria-label={`${interval.memoryId} on ${interval.controllerId}, session ${interval.sessionNumber}`}
                      onClick={() => onSelect(interval)}
                      onMouseEnter={(event) => setHover({ interval, x: event.clientX, y: event.clientY })}
                      onMouseMove={(event) => setHover({ interval, x: event.clientX, y: event.clientY })}
                      onMouseLeave={() => setHover(null)}
                    >
                      <span className="block truncate px-1 leading-7">
                        S{interval.sessionNumber} {interval.memoryId}
                      </span>
                    </button>
                  );
                })}
            </div>
          </div>
        ))}
      </div>
      <div className="mt-2 grid grid-cols-1 sm:grid-cols-[9.5rem_1fr]">
        <span />
        <div className="flex justify-between font-mono text-[0.68rem] text-muted">
          <span>0 ms</span>
          <span>{formatMs(axis)}</span>
        </div>
      </div>
      {hover ? <HoverTip x={hover.x} y={hover.y} interval={hover.interval} /> : null}
    </div>
  );
}

export function UtilizationHeatmap({ view }: { view: DerivedView }) {
  const axis = view.axisEndMs;
  if (view.controllers.length === 0 || axis <= 0) {
    return <EmptyChart label="No controller activity is available for this algorithm." />;
  }

  return (
    <div className="space-y-3">
      {view.controllers.map((row) => (
        <div key={row.controllerId} className="grid grid-cols-1 gap-2 lg:grid-cols-[9.5rem_1fr_11rem]">
          <div>
            <div className="font-mono text-[0.75rem] text-slate-200">{row.controllerId}</div>
            <div className="text-[0.72rem] text-muted">{formatPercent(row.utilization)} busy</div>
          </div>
          <div className="relative h-8 overflow-hidden rounded bg-ink">
            {row.periods.map((period, index) => {
              const width = ((period.endMs - period.startMs) / axis) * 100;
              const title =
                period.kind === "busy"
                  ? `${period.memoryId} · session ${period.sessionIndex} · ${formatMs(period.endMs - period.startMs)} · ${formatMw(period.powerMw)}`
                  : `Idle · ${formatMs(period.endMs - period.startMs)}`;
              return (
                <div
                  key={`${row.controllerId}-${index}`}
                  title={title}
                  className="absolute top-0 h-full"
                  style={{
                    left: `${(period.startMs / axis) * 100}%`,
                    width: `${width}%`,
                    background: period.kind === "busy" ? controllerColor(row.controllerId) : "transparent",
                    opacity: period.kind === "busy" ? 0.45 + row.utilization * 0.55 : 1,
                  }}
                />
              );
            })}
          </div>
          <div className="font-mono text-[0.72rem] leading-5 text-slate-300">
            <div>Busy {formatMs(row.busyMs)}</div>
            <div>Idle {formatMs(row.idleMs)}</div>
            {row.overlap ? <div className="text-warn">Overlapping assignments</div> : null}
          </div>
        </div>
      ))}
    </div>
  );
}

export function PowerTimeline({
  view,
  powerCapMw,
}: {
  view: DerivedView;
  powerCapMw: number | null;
}) {
  const controllerIds = view.controllers.map((row) => row.controllerId);
  const rows = powerChartRows(view.powerSamples, controllerIds);
  const violations = view.powerSamples.filter((sample) => sample.aboveCap);
  const headroom = powerCapMw == null ? null : powerCapMw - view.peakDerivedMw;

  if (rows.length === 0) {
    return <EmptyChart label="No power samples are available for this algorithm." />;
  }

  const yMax = Math.max(powerCapMw ?? 0, view.peakDerivedMw, 1) * 1.08;

  return (
    <div>
      <div className="mb-3 flex flex-wrap gap-4 text-[0.75rem] text-slate-300">
        <span>Peak {formatMw(view.peakDerivedMw)}</span>
        <span>Global cap {powerCapMw == null ? "—" : formatMw(powerCapMw)}</span>
        <span>Headroom at peak {headroom == null ? "—" : formatMw(headroom)}</span>
        <span className={violations.length > 0 ? "text-fail" : "text-pass"}>
          {violations.length > 0 ? `${violations.length} samples above the cap` : "No sample above the cap"}
        </span>
      </div>
      <div className="h-72 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={rows} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
            <CartesianGrid stroke={CHART.grid} strokeDasharray="3 3" />
            <XAxis
              dataKey="t"
              type="number"
              domain={[0, view.axisEndMs]}
              stroke={CHART.axis}
              tick={tick}
              tickFormatter={(value: number) => `${value}`}
              label={{ value: "ms", position: "insideBottomRight", offset: -4, fill: CHART.label, fontSize: 11 }}
            />
            <YAxis
              domain={[0, yMax]}
              stroke={CHART.axis}
              tick={tick}
              tickFormatter={(value: number) => `${value}`}
              label={{ value: "mW", angle: -90, position: "insideLeft", fill: CHART.label, fontSize: 11 }}
            />
            <Tooltip
              {...tooltipTheme}
              labelFormatter={(value) => formatMs(Number(value))}
              formatter={(value, name) => [formatMw(Number(value)), String(name)]}
            />
            {controllerIds.map((id) => (
              <Area
                key={id}
                type="stepAfter"
                dataKey={id}
                name={id}
                stackId="power"
                stroke={controllerColor(id)}
                fill={controllerColor(id)}
                fillOpacity={0.55}
                isAnimationActive={false}
              />
            ))}
            {powerCapMw != null ? (
              <ReferenceLine
                y={powerCapMw}
                stroke={CHART.fail}
                strokeDasharray="4 4"
                label={{ value: `Cap ${formatMw(powerCapMw)}`, fill: CHART.fail, fontSize: 11, position: "insideTopRight" }}
              />
            ) : null}
          </AreaChart>
        </ResponsiveContainer>
      </div>
      {violations.length > 0 ? (
        <ul className="mt-3 space-y-1 text-[0.75rem] text-fail">
          {violations.slice(0, 6).map((sample) => (
            <li key={`${sample.startMs}-${sample.endMs}`}>
              {formatMs(sample.startMs)} to {formatMs(sample.endMs)} at {formatMw(sample.totalMw)}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

export function AlgorithmComparison({
  items,
  selectedId,
  onSelect,
  presentation = "multi",
}: {
  items: PMICComparisonItem[];
  selectedId: string;
  onSelect: (algorithm: string) => void;
  presentation?: "single" | "multi";
}) {
  const ordered = DISPLAY_ORDER.map((id) => items.find((item) => item.algorithm === id)).filter(
    (item): item is PMICComparisonItem => item != null,
  );
  const shown = presentation === "single" ? ordered.slice(0, 1) : ordered;
  if (shown.length === 0) return null;

  return (
    <div className="space-y-4">
      {presentation === "single" ? (
        <SingleMakespanBar item={shown[0]} />
      ) : (
        <div className="h-56 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={shown} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
              <CartesianGrid stroke={CHART.grid} strokeDasharray="3 3" />
              <XAxis dataKey="algorithm_code" stroke={CHART.axis} tick={{ fill: VL_COLORS.textSoft, fontSize: 12 }} />
              <YAxis
                stroke={CHART.axis}
                tick={tick}
                tickFormatter={(value: number) => `${value}`}
                label={{ value: "ms", angle: -90, position: "insideLeft", fill: CHART.label, fontSize: 11 }}
              />
              <Tooltip
                {...tooltipTheme}
                formatter={(value, name) => [name === "makespan_ms" ? formatMs(Number(value)) : String(value), "Makespan"]}
              />
              <Bar dataKey="makespan_ms" radius={[3, 3, 0, 0]} isAnimationActive={false} onClick={(_row, index) => onSelect(String(shown[index].algorithm))}>
                {shown.map((item) => (
                  <Cell
                    key={item.algorithm}
                    cursor="pointer"
                    fill={item.algorithm === selectedId ? CHART.current : item.is_valid ? CHART.primary : CHART.fail}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
      <ComparisonRows items={shown} selectedId={selectedId} onSelect={onSelect} selectable={presentation === "multi"} />
    </div>
  );
}

function SingleMakespanBar({ item }: { item: PMICComparisonItem }) {
  const makespanLabel = item.makespan_ms > 0 ? formatMs(item.makespan_ms) : "—";
  return (
    <div className="h-24 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={[item]}
          layout="vertical"
          margin={{ top: 8, right: 16, left: 8, bottom: 4 }}
        >
          <CartesianGrid stroke={CHART.grid} strokeDasharray="3 3" horizontal={false} />
          <XAxis
            type="number"
            stroke={CHART.axis}
            tick={{ fill: VL_COLORS.textSoft, fontSize: 11 }}
            domain={[0, (dataMax: number) => (dataMax > 0 ? dataMax * 1.35 : 1)]}
            tickFormatter={(value: number) => `${value}`}
            label={{ value: "ms", position: "insideBottomRight", offset: -2, fill: CHART.label, fontSize: 11 }}
          />
          <YAxis
            type="category"
            dataKey="algorithm_code"
            stroke={CHART.axis}
            width={72}
            tick={{ fill: CHART.text, fontSize: 12 }}
          />
          <Tooltip content={<MakespanTooltip />} cursor={{ fill: "rgba(107, 193, 242, 0.08)" }} />
          <Bar
            dataKey="makespan_ms"
            fill={item.is_valid ? CHART.primary : CHART.fail}
            radius={[0, 3, 3, 0]}
            barSize={28}
            isAnimationActive={false}
          >
            <LabelList
              dataKey="makespan_ms"
              position="right"
              formatter={() => makespanLabel}
              fill={CHART.text}
              fontSize={12}
              fontWeight={600}
            />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

function MakespanTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean;
  payload?: Array<{ value?: number | string }>;
  label?: string | number;
}) {
  if (!active || !payload?.length) return null;
  const makespan = Number(payload[0]?.value);
  return (
    <div className="rounded border border-line bg-tooltip px-2.5 py-1.5 text-xs text-slate-100 shadow-lg">
      <div className="font-medium">{label}</div>
      <div className="mt-0.5 text-slate-100">Makespan {makespan > 0 ? formatMs(makespan) : "—"}</div>
    </div>
  );
}

function ComparisonRows({
  items,
  selectedId,
  onSelect,
  selectable,
}: {
  items: PMICComparisonItem[];
  selectedId: string;
  onSelect: (algorithm: string) => void;
  selectable: boolean;
}) {
  return (
    <div className="overflow-x-auto">
      <table>
        <thead>
          <tr>
            <th>Algorithm</th>
            <th>Makespan</th>
            <th>Sessions</th>
            <th>Peak power</th>
            <th>Feasibility</th>
            <th>Violations</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => {
            const selected = item.algorithm === selectedId;
            return (
              <tr key={item.algorithm} className={selected && selectable ? "bg-highlight" : undefined}>
                <td className="font-medium text-slate-100">
                  {selectable ? (
                    <button
                      type="button"
                      className="text-left font-medium text-slate-100"
                      onClick={() => onSelect(item.algorithm)}
                    >
                      {item.algorithm_code}
                    </button>
                  ) : (
                    <span>{item.algorithm_code}</span>
                  )}
                  <div className="text-[0.68rem] font-normal text-muted">{item.solver_status}</div>
                </td>
                <td className="font-mono">{item.makespan_ms > 0 ? formatMs(item.makespan_ms) : "—"}</td>
                <td className="font-mono">{item.session_count}</td>
                <td className="font-mono">{formatMw(item.peak_power_mw)}</td>
                <td>
                  <span className={item.is_valid ? "text-pass" : "text-fail"}>{item.feasibility_status}</span>
                  <div className="text-[0.68rem] text-muted">{item.is_valid ? "Constraints satisfied" : "Constraints failed"}</div>
                </td>
                <td className="max-w-[18rem] text-[0.75rem] text-slate-300">
                  {item.violations.length === 0 ? "None reported" : item.violations.join(" ")}
                  {item.rejection_reason ? <div className="mt-1 text-warn">{item.rejection_reason}</div> : null}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function HoverTip({ interval, x, y }: { interval: MemoryInterval; x: number; y: number }) {
  return (
    <div
      className="pointer-events-none fixed z-50 w-64 rounded border border-line bg-tooltip p-2 text-[0.72rem] shadow-lg"
      style={{ left: Math.min(x + 12, window.innerWidth - 280), top: y + 12 }}
    >
      <div className="font-medium text-slate-100">{interval.memoryId}</div>
      <div className="mt-1 space-y-0.5 text-slate-300">
        <div>Controller {interval.controllerId}</div>
        <div>Session {interval.sessionNumber}</div>
        <div>Domain {interval.domain}</div>
        <div>Start {formatMs(interval.startMs)}</div>
        <div>Completion {formatMs(interval.endMs)}</div>
        <div>Duration {formatMs(interval.durationMs)}</div>
        <div>Power {formatMw(interval.powerMw)}</div>
      </div>
    </div>
  );
}

function EmptyChart({ label }: { label: string }) {
  return <p className="rounded bg-field px-3 py-6 text-sm text-muted">{label}</p>;
}

function uniqueSessions(view: DerivedView): number[] {
  if (view.sessions.length > 0) {
    return view.sessions.map((session) => session.sessionNumber);
  }
  return [...new Set(view.intervals.map((item) => item.sessionNumber))].sort((a, b) => a - b);
}
