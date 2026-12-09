interface Props {
  fpy: string;
  fpyLoss: string;
  eligibleDies: string;
}

export function KpiSummary({ fpy, fpyLoss, eligibleDies }: Props) {
  const items = [
    { label: "FPY", value: fpy, tone: "text-[var(--green)]" },
    { label: "FPY LOSS", value: fpyLoss, tone: "text-[var(--amber)]" },
    { label: "ELIGIBLE DIES", value: eligibleDies, tone: "text-[var(--cyan)]" },
  ];
  return (
    <section aria-label="KPI summary" className="grid grid-cols-1 gap-4 sm:grid-cols-3">
      {items.map((item) => (
        <div key={item.label} className="vl-card px-5 py-4">
          <div className="vl-label">{item.label}</div>
          <div className={`vl-kpi-value mt-2 font-mono text-3xl font-bold ${item.tone}`}>{item.value}</div>
        </div>
      ))}
    </section>
  );
}
