import type { DashboardViewModel } from "../services/yieldImprovementViewModel";
import { Expandable } from "./Expandable";

interface Props {
  dataQuality: DashboardViewModel["dataQuality"];
  notices: DashboardViewModel["notices"];
}

function gapList(items: string[], empty: string) {
  if (items.length === 0) {
    return <p className="text-sm text-[var(--muted)]">{empty}</p>;
  }
  return (
    <ul className="list-disc pl-5 text-sm text-[var(--text-soft)]">
      {items.map((item) => (
        <li key={item}>{item}</li>
      ))}
    </ul>
  );
}

export function DataQuality({ dataQuality, notices }: Props) {
  return (
    <section className="vl-card px-5 py-4" aria-label="Data quality">
      <div className="flex items-center justify-between gap-3">
        <h2 className="vl-section-title">Data quality</h2>
      </div>
      {notices.nearLimit ? (
        <p className="mt-3 rounded border border-[var(--amber)]/35 bg-[var(--amber-dim)] px-3 py-2 text-sm text-[var(--amber)]">
          {notices.nearLimit}
        </p>
      ) : null}
      {notices.sequenceCensoring ? (
        <p className="mt-3 rounded border border-[var(--line)] bg-[var(--panel-2)] px-3 py-2 text-sm text-[var(--text-soft)]">
          {notices.sequenceCensoring}
        </p>
      ) : null}
      <div className="mt-3">
        <h3 className="vl-label">Required gaps</h3>
        {gapList(dataQuality.required, "none recorded")}
      </div>
      <Expandable title="Recommended and detector-specific gaps">
        <h3 className="vl-label">Recommended</h3>
        {gapList(dataQuality.recommended, "none recorded")}
        <h3 className="vl-label mt-2">Detector-specific</h3>
        {gapList(dataQuality.detectorSpecific, "none recorded")}
      </Expandable>
    </section>
  );
}
