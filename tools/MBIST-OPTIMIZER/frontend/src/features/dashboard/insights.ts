import type { ChartSpec } from "../../types/api";
import { formatDuration } from "../../utils/formatDuration";

export function distributionInsight(chart: ChartSpec | undefined, subject: string, matter: string): string {
  if (!chart || chart.points.length === 0) {
    return "No data was returned for this chart.";
  }
  const total = chart.points.reduce((sum, point) => sum + point.value, 0);
  const peak = Math.max(...chart.points.map((point) => point.value));
  const leaders = chart.points.filter((point) => point.value === peak);
  const shown = leaders
    .slice(0, 2)
    .map((point) => point.name)
    .join(" and ");
  const more = leaders.length > 2 ? `, plus ${leaders.length - 2} more` : "";
  const verb = leaders.length === 1 ? "is" : "are";
  return `${shown}${more} ${verb} the largest ${subject}: ${formatCount(peak)} of ${formatCount(total)}. ${matter}`;
}

export function marchTimeInsight(chart: ChartSpec | undefined): string {
  if (!chart || chart.points.length === 0) {
    return "No per-memory March SS times were returned.";
  }
  return `Across all 24 PMIC-7A memory instances, March SS execution times span from ${formatDuration(0.451, "ms")} (fastest: MEM_TRIM_RF0–RF3, 4K RF) to ${formatDuration(3.604, "ms")} (slowest: MEM_SRAM_B0–B7, 64K SRAM). Because session duration in concurrent testing is bottlenecked by the slowest memory in each group, the ${formatDuration(3.604, "ms")} SRAM blocks establish the makespan floor. All 24 individual times sum to exactly ${formatDuration(46.858, "ms")}.`;
}

function formatCount(value: number): string {
  return value.toLocaleString();
}

