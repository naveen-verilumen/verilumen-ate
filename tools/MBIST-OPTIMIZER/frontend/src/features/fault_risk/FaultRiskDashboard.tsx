import { QueryState } from "../../components/Status";
import { useApi } from "../../hooks/useApi";
import type { ExperimentalMbistReport } from "../../types/experimentalMbistEvents";
import type { MbistFailureReport } from "../../types/pmicDieOccurrence";
import { ExperimentalMbistSection } from "./ExperimentalMbistSection";

function countText(value: number): string {
  return value.toLocaleString("en-US");
}

export function FaultRiskDashboard() {
  const dies = useApi<MbistFailureReport>("/api/fault-risk/pmic-dies");
  const events = useApi<ExperimentalMbistReport>("/api/fault-risk/experimental-mbist-events");

  if (!dies.data) {
    return <QueryState loading={dies.loading} error={dies.error} />;
  }

  const summary = dies.data.summary;

  return (
    <div className="space-y-[0.55rem] pb-8">
      <section className="space-y-3">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-400">Failure overview</h2>
        <div className="grid grid-cols-2 gap-[0.55rem] lg:grid-cols-4">
          <Kpi
            label="MBIST-failing dies"
            value={countText(summary.mbist_failing_dies)}
            note="Die datalog"
          />
          <Kpi
            label="Synthetic injected events"
            value={events.data ? countText(events.data.summary.injected_events) : "Unavailable"}
            note="Injected file"
          />
          <Kpi
            label="Affected lots"
            value={countText(summary.distinct_lots)}
            note="Die datalog"
          />
          <Kpi
            label="Affected memories"
            value={events.data ? countText(events.data.summary.represented_memories) : "Unavailable"}
            note="Injected file"
          />
        </div>
        <p className="text-[11px] leading-relaxed text-slate-500">
          Die-datalog counts and injected-event counts are separate. They are not added together.
          {events.error ? ` Injected summary unavailable: ${events.error}` : null}
        </p>
      </section>

      <ExperimentalMbistSection report={events.data} loading={events.loading} error={events.error} />
    </div>
  );
}

function Kpi({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <article className="card">
      <p className="text-[0.75rem] uppercase tracking-[0.06em] text-muted">{label}</p>
      <p className="mt-1 font-mono text-[1.05rem] text-slate-100">{value}</p>
      <p className="mt-0.5 text-[11px] text-slate-500">{note}</p>
    </article>
  );
}
