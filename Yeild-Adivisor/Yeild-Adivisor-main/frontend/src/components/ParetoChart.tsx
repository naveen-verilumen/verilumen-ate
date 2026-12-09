import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { VL_COLORS, VL_RECHARTS_AXIS, VL_RECHARTS_TOOLTIP } from "@verilumen/ui/chartTheme";
import type { ParetoDisplayRow } from "../services/yieldImprovementViewModel";

interface Props {
  rows: ParetoDisplayRow[];
  unavailableNote: string | null;
}

export function ParetoChart({ rows, unavailableNote }: Props) {
  if (rows.length === 0) {
    return (
      <section className="vl-card px-5 py-4" aria-label="Failure Pareto">
        <h2 className="vl-section-title">Where is yield lost?</h2>
        <p className="mt-3 text-sm text-[var(--muted)]">{unavailableNote ?? "PRIMARY_FAILURE Pareto is not available."}</p>
      </section>
    );
  }
  return (
    <section className="vl-card px-5 py-4" aria-label="Failure Pareto">
      <h2 className="vl-section-title">Where is yield lost?</h2>
      <p className="mt-1 text-xs text-[var(--muted)]">PRIMARY_FAILURE only. Values copied from the analysis output.</p>
      <div className="mt-4 h-64">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} layout="vertical" margin={{ left: 16, right: 16, top: 8, bottom: 8 }}>
            <XAxis
              type="number"
              domain={[0, 100]}
              stroke={VL_RECHARTS_AXIS.stroke}
              tick={VL_RECHARTS_AXIS.tick}
              tickFormatter={(value: number) => `${value}%`}
            />
            <YAxis
              type="category"
              dataKey="displayLabel"
              width={220}
              stroke={VL_RECHARTS_AXIS.stroke}
              tick={{ ...VL_RECHARTS_AXIS.tick, fill: VL_COLORS.textSoft }}
              interval={0}
            />
            <Tooltip
              contentStyle={VL_RECHARTS_TOOLTIP.contentStyle}
              labelStyle={VL_RECHARTS_TOOLTIP.labelStyle}
              itemStyle={VL_RECHARTS_TOOLTIP.itemStyle}
              formatter={(value) => [`${Number(value).toFixed(1)}% of fails`, "Share of fails"]}
              labelFormatter={(label) => String(label)}
            />
            <Bar dataKey="shareOfFailsPct" fill={VL_COLORS.cyan} radius={[0, 3, 3, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <ul className="mt-3 space-y-1 text-sm text-[var(--text-soft)]">
        {rows.map((row) => (
          <li key={row.failureKey}>
            <span className="font-medium text-[var(--text-bright)]">{row.displayLabel}</span>
            {" · "}
            {row.affectedDiesLabel} dies
            {" · "}
            {row.shareOfFailsLabel} of fails
            {" · "}
            {row.percentageOfEligibleLabel} of eligible
          </li>
        ))}
      </ul>
    </section>
  );
}
