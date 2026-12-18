import { reportUrl } from "../api";
import { useStore } from "../store";
import { Badge, Metric, Panel, Table, btnCls } from "../ui";
import { allRisks } from "./Results";

export default function Report() {
  const { s } = useStore();
  const r = s.result;
  if (!r) return <Panel>Run the configurator on the Results page first.</Panel>;
  const risks = allRisks(r, s.job);
  const n = (k: string) => risks.filter((x) => x.Severity === k).length;
  return (
    <>
      <Panel title="Engineering report" right={<a className={btnCls} href={reportUrl(r.run_id)} download="LoadBoard_Configurator_Report.xlsx">Download Excel report</a>}>
        <p className="text-sm">{r.explanation}</p>
        <p className="mt-2 text-xs text-slate-400">
          {s.job?.status === "done" ? "Advisor results are included in the report." : "The advisor has not finished: the report downloaded now will not include advisor sections."}
        </p>
      </Panel>
      <div className="mb-4 grid gap-3 grid-cols-3"><Metric label="High risks" value={n("High")} /><Metric label="Medium risks" value={n("Medium")} /><Metric label="Low risks" value={n("Low")} /></div>
      <Panel title="Risk summary" right={<Badge kind="cyan">source: {r.source}</Badge>}><Table rows={risks} sev="Severity" /></Panel>
    </>
  );
}
