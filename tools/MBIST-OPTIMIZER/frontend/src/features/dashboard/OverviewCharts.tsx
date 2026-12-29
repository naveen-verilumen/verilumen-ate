import { useEffect, useState, type ReactNode } from "react";
import { Bar, BarChart, CartesianGrid, Cell, LabelList, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { ChartSpec } from "../../types/api";
import { formatDuration } from "../../utils/formatDuration";
import { CHART, tick, tooltipStyle } from "./chartTheme";

const FILLS = [CHART.primary, CHART.current, CHART.adaptive, CHART.pass, CHART.warning, CHART.fail, CHART.label];

export function InsightCard({ title, insight, children }: { title: string; insight: string; children: ReactNode }) {
  return (
    <article className="card flex h-full flex-col">
      <h3 className="text-[0.95rem] font-semibold text-slate-100">{title}</h3>
      <div className="mt-3 min-h-64 flex-1 w-full min-w-0">{children}</div>
      <div className="mt-3">
        <p className="text-[11px] uppercase tracking-wide text-slate-500">What this tells you</p>
        <p className="mt-1 text-sm leading-5 text-slate-300">{insight}</p>
      </div>
    </article>
  );
}

function ChartValues({ label, items }: { label: string; items: { name: string; value: string }[] }) {
  return (
    <ul className="sr-only" aria-label={label}>
      {items.map((item) => (
        <li key={item.name}>
          {item.name}: {item.value}
        </li>
      ))}
    </ul>
  );
}

function useNarrowChart() {
  const [narrow, setNarrow] = useState(false);
  useEffect(() => {
    const query = window.matchMedia("(max-width: 480px)");
    const update = () => setNarrow(query.matches);
    update();
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  return narrow;
}

export function CountBars({ chart, unit }: { chart: ChartSpec | undefined; unit: string }) {
  const narrow = useNarrowChart();
  if (!chart || chart.points.length === 0) {
    return <EmptyChart />;
  }
  const crowded = chart.points.length >= 8;
  const angled = narrow || crowded;
  return (
    <div>
      <ChartValues
        label={`${chart.title} values`}
        items={chart.points.map((point) => ({ name: point.name, value: `${point.value} ${unit}` }))}
      />
      <div aria-hidden="true">
        <ResponsiveContainer width="100%" height={narrow ? 280 : crowded ? 300 : 256}>
          <BarChart accessibilityLayer={false} data={chart.points} margin={{ top: 8, right: 8, left: 0, bottom: angled ? 8 : 8 }}>
        <CartesianGrid stroke={CHART.grid} vertical={false} />
        <XAxis
          dataKey="name"
          interval={0}
          angle={angled ? -40 : 0}
          textAnchor={angled ? "end" : "middle"}
          height={narrow ? 78 : crowded ? 80 : 32}
          tick={narrow ? { ...tick, fontSize: 10 } : tick}
        />
        <YAxis tick={tick} width={narrow ? 28 : 48} />
        <Tooltip
          contentStyle={tooltipStyle}
          labelFormatter={(label) => String(label)}
          formatter={(value) => [`${value} ${unit}`, chart.title]}
        />
        <Bar dataKey="value" fill={CHART.primary} radius={[3, 3, 0, 0]} isAnimationActive={false} />
      </BarChart>
      </ResponsiveContainer>
      </div>
    </div>
  );
}

export function CountDonut({
  chart,
  unit,
  colorFor,
  showShare = false,
}: {
  chart: ChartSpec | undefined;
  unit: string;
  colorFor?: (name: string, index: number) => string;
  showShare?: boolean;
}) {
  if (!chart || chart.points.length === 0) {
    return <EmptyChart />;
  }
  const total = chart.points.reduce((sum, point) => sum + point.value, 0);
  const rows = chart.points.map((point, index) => ({
    name: point.name,
    value: point.value,
    fill: colorFor ? colorFor(point.name, index) : FILLS[index % FILLS.length],
  }));
  return (
    <div className="chart-donut flex h-full flex-col">
      <ChartValues
        label={`${chart.title} values`}
        items={rows.map((point) => {
          const share = total > 0 ? (point.value / total) * 100 : 0;
          const detail = showShare ? `${point.value.toLocaleString()} (${share.toFixed(1)}%)` : `${point.value.toLocaleString()} ${unit}`;
          return { name: point.name, value: detail };
        })}
      />
      <div className="chart-donut-plot h-52" aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart accessibilityLayer={false}>
            <Pie rootTabIndex={-1} data={rows} dataKey="value" nameKey="name" innerRadius={52} outerRadius={80} paddingAngle={1} stroke={CHART.panel} isAnimationActive={false}>
              {rows.map((point) => (
                <Cell key={point.name} fill={point.fill} />
              ))}
            </Pie>
            <Tooltip
              contentStyle={tooltipStyle}
              formatter={(value, name) => {
                const count = Number(value);
                const share = total > 0 ? (count / total) * 100 : 0;
                const detail = showShare ? `${count.toLocaleString()} (${share.toFixed(1)}%)` : `${count.toLocaleString()} ${unit}`;
                return [detail, String(name)];
              }}
            />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <ul className="mt-2 flex flex-wrap gap-x-3 gap-y-1">
        {rows.map((point) => (
          <li key={point.name} className="flex items-center gap-1.5 text-xs text-slate-300">
            <span className="h-2.5 w-2.5 shrink-0 rounded-sm" style={{ backgroundColor: point.fill }} aria-hidden />
            {point.name}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function MemoryMarchBars({ chart }: { chart: ChartSpec | undefined }) {
  if (!chart || chart.points.length === 0) {
    return <EmptyChart />;
  }

  const slowestVal = Math.max(...chart.points.map((p) => p.value));
  const fastestVal = Math.min(...chart.points.map((p) => p.value));

  return (
    <div className="w-full min-w-0 space-y-3">
      <ChartValues
        label={`${chart.title} values`}
        items={chart.points.map((point) => ({ name: point.name, value: formatDuration(point.value, "ms") }))}
      />
      <div className="flex flex-wrap items-center justify-between gap-3 text-xs">
        <div className="flex flex-wrap items-center gap-4">
          <div className="flex items-center gap-1.5 text-slate-300">
            <span className="h-2.5 w-2.5 shrink-0 rounded-sm bg-fail" aria-hidden />
            <span>Slowest: <strong className="font-mono text-fail">{formatDuration(slowestVal, "ms")}</strong> (MEM_SRAM_B0–B7)</span>
          </div>
          <div className="flex items-center gap-1.5 text-slate-300">
            <span className="h-2.5 w-2.5 shrink-0 rounded-sm bg-pass" aria-hidden />
            <span>Fastest: <strong className="font-mono text-pass">{formatDuration(fastestVal, "ms")}</strong> (MEM_TRIM_RF0–RF3)</span>
          </div>
        </div>
        <div className="text-slate-400">
          Serial Sum: <strong className="font-mono text-slate-200">{formatDuration(46.858, "ms")}</strong> · Mean: <span className="font-mono">{formatDuration(chart.average ?? 1.952, "ms")}</span> · Median: <span className="font-mono">{formatDuration(chart.median ?? 1.577, "ms")}</span>
        </div>
      </div>

      <div className="w-full h-[720px]" aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            accessibilityLayer={false}
            data={chart.points}
            layout="vertical"
            margin={{ top: 8, right: 80, left: 16, bottom: 8 }}
          >
            <CartesianGrid stroke={CHART.grid} horizontal={false} />
            <XAxis
              type="number"
              domain={[0, 4.2]}
              tick={tick}
              tickFormatter={(value) => formatDuration(Number(value), "ms")}
            />
            <YAxis
              type="category"
              dataKey="name"
              width={132}
              tick={tick}
              interval={0}
            />
            <Tooltip
              contentStyle={tooltipStyle}
              formatter={(value, _name, item) => {
                const val = Number(value);
                const isSlowest = Math.abs(val - slowestVal) < 1e-4;
                const isFastest = Math.abs(val - fastestVal) < 1e-4;
                const tag = isSlowest ? " (Slowest)" : isFastest ? " (Fastest)" : "";
                return [`${formatDuration(val, "ms")}${tag}`, item.payload.name];
              }}
            />
            <Bar dataKey="value" radius={[0, 3, 3, 0]} barSize={16} isAnimationActive={false}>
              {chart.points.map((entry) => {
                const isSlowest = Math.abs(entry.value - slowestVal) < 1e-4;
                const isFastest = Math.abs(entry.value - fastestVal) < 1e-4;
                const fill = isSlowest ? CHART.fail : isFastest ? CHART.pass : CHART.primary;
                return <Cell key={entry.name} fill={fill} />;
              })}
              <LabelList
                dataKey="value"
                position="right"
                offset={8}
                formatter={(val) => formatDuration(Number(val), "ms")}
                fill={CHART.text}
                fontSize={11}
              />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

function EmptyChart() {
  return <p className="text-sm text-slate-500">No data was returned for this chart.</p>;
}
