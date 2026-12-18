import { Panel, Table, inputCls } from "../ui";
import { useStore } from "../store";

export default function Project() {
  const { s, set } = useStore();
  const p = s.project, d = s.defaults;
  const upd = (x: Partial<typeof p>) => set({ project: { ...p, ...x }, result: null, job: null });
  const pkg = d?.package.find((r) => r.Parameter === "Package")?.Value;
  return (
    <>
      <Panel title="Project configuration">
        <div className="grid gap-3 md:grid-cols-2">
          <label className="text-sm">Device name<input className={inputCls} value={p.device} maxLength={64} onChange={(e) => upd({ device: e.target.value })} /></label>
          <label className="text-sm">Target site count
            <input className={inputCls} type="number" min={1} max={d?.max_sites ?? 32} value={p.target}
              onChange={(e) => upd({ target: Math.min(d?.max_sites ?? 32, Math.max(1, Math.round(Number(e.target.value) || 1))) })} /></label>
          <label className="text-sm">Tester class<input className={inputCls} readOnly value={String(d?.system.Tester_Class ?? "")} /></label>
          <label className="text-sm">Package type<input className={inputCls} readOnly value={String(pkg ?? "")} /></label>
          <label className="text-sm">Scenario
            <select className={inputCls} value={p.scenario} onChange={(e) => upd({ scenario: e.target.value as typeof p.scenario })}>
              <option value="target">Target (buy cards as needed, slot-limited)</option>
              <option value="installed">Installed (fixed card inventory)</option>
            </select></label>
        </div>
      </Panel>
      <Panel title="Board requirements (05_Board_Inputs.xlsx)"><Table rows={d?.board} /></Panel>
      <Panel title="Package"><Table rows={d?.package} /></Panel>
    </>
  );
}
