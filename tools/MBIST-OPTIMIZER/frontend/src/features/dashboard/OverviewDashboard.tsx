import { QueryState } from "../../components/Status";
import { useApi } from "../../hooks/useApi";
import type { DashboardOverview } from "../../types/api";
import { memoryTypeColor } from "./chartPresentation";
import { CountBars, CountDonut, InsightCard, MemoryMarchBars } from "./OverviewCharts";
import { distributionInsight, marchTimeInsight } from "./insights";
import { formatLabeledDuration } from "../../utils/formatDuration";

const MARCH_COPY: Record<string, string> = {
  "inventory-serial-march": "Sum of all 24 PMIC-7A memory March SS times if tested sequentially.",
  "die-mean-march": "Legacy reference (retired).",
  "die-mean-total": "Legacy reference (retired).",
};

export function OverviewDashboard() {
  const { data, error, loading } = useApi<DashboardOverview>("/api/dashboard/overview");
  if (!data) {
    return <QueryState loading={loading} error={error} />;
  }
  const charts = new Map(data.distributions.map((chart) => [chart.id, chart]));
  const failingDies = data.mbist_failing_dies;
  const failRate = data.mbist_die_fail_rate_pct;
  const passingDies = data.mbist_passing_dies;
  const failingValue =
    failingDies == null
      ? "Unavailable"
      : failRate == null
        ? failingDies.toLocaleString("en-US")
        : `${failingDies.toLocaleString("en-US")} (${failRate.toLocaleString("en-US", {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2,
          })}%)`;

  const cards = [
    {
      label: "Memory instances",
      value: data.memory_count.toLocaleString("en-US"),
      subtitle: "24 on-chip PMIC-7A memories",
    },
    {
      label: "Dies",
      value: data.die_count.toLocaleString("en-US"),
      subtitle: "5 lots · 30 wafers · 100 dies/wafer",
    },
    {
      label: "MBIST failing dies",
      value: failingValue,
      subtitle:
        passingDies == null
          ? "Passing-die count was not in the overview response."
          : `${passingDies.toLocaleString("en-US")} passing dies in the overview response.`,
    },
  ];

  return (
    <div className="space-y-[0.55rem]">
      <h1>Overview</h1>
      <p className="max-w-3xl text-[0.86rem] leading-6 text-slate-300">{data.synthetic_notice}</p>
      <p className="max-w-3xl text-[0.86rem] leading-6 text-muted">
        The source contains synthetic modeled ATE estimates, not measured tester data.
      </p>

      <div className="grid grid-cols-1 gap-[0.55rem] sm:grid-cols-3">
        {cards.map((card) => (
          <article key={card.label} className="card">
            <p className="text-[0.75rem] uppercase tracking-[0.06em] text-muted">{card.label}</p>
            <p className="mt-1 font-mono text-[1.05rem] text-slate-100">{card.value}</p>
            <p className="mt-1 text-[0.75rem] text-muted">{card.subtitle}</p>
          </article>
        ))}
      </div>

      <section className="space-y-3">
        <div>
          <h2 className="text-[0.78rem] font-bold uppercase tracking-[0.06em] text-muted">March SS Execution Time</h2>
          <p className="mt-1 text-sm text-slate-400">Sequential execution sum of March SS algorithm across all 24 on-chip PMIC-7A memories.</p>
        </div>
        <div className="grid grid-cols-1 gap-[0.55rem] sm:grid-cols-3">
          {data.time_quantities.map((item) => (
            <article key={item.id} className="card">
              <p className="text-[0.72rem] uppercase tracking-[0.06em] text-accent">{item.label}</p>
              <p className="mt-1 font-mono text-[1.05rem] text-slate-100">
                {formatLabeledDuration(item.value, item.unit)}
              </p>
              <p className="mt-2 text-sm leading-5 text-slate-300">{MARCH_COPY[item.id] ?? item.description}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="grid grid-cols-1 gap-[0.55rem] lg:grid-cols-2">
        <InsightCard
          title="Memory type"
          insight={distributionInsight(
            charts.get("memory-type"),
            "memory type",
            "March SS time depends on words, ports, and clock stored with each memory. PMIC-7A includes SRAM_SP (12), SRAM_DP (8), and RF_2P (4). ROM is absent.",
          )}
        >
          <CountDonut chart={charts.get("memory-type")} unit="memories" colorFor={memoryTypeColor} showShare />
        </InsightCard>

        <InsightCard
          title="Controller distribution"
          insight={distributionInsight(
            charts.get("controller"),
            "controller",
            "Counts are the stored controller_id assignments (CTRL_SRAM_0: 4, CTRL_SRAM_1: 4, CTRL_SEQ_0: 8, CTRL_ANA_0: 8). Not a measured utilization percentage.",
          )}
        >
          <CountBars chart={charts.get("controller")} unit="memories" />
        </InsightCard>
      </section>

      <InsightCard
        title="March SS time per memory (24 instances)"
        insight={marchTimeInsight(charts.get("march-ss-time"))}
      >
        <MemoryMarchBars chart={charts.get("march-ss-time")} />
      </InsightCard>
    </div>
  );
}
