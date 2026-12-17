import { Assumption, Panel, Table, inputCls } from "../ui";
import { useStore } from "../store";
import type { Row } from "../api";

const num = (v: unknown) => (typeof v === "number" ? v : 0);

export default function Resources() {
  const { s, set } = useStore();
  const d = s.defaults;
  if (!d) return <Panel>Loading…</Panel>;
  const fields = d.card_override_fields;
  const eff = (r: Row, f: string) => s.edits[String(r.Card_Type)]?.[f] ?? r[f];
  const setEdit = (t: string, f: string, raw: string, def: number) => {
    const v = Number(raw);
    const e = { ...s.edits, [t]: { ...(s.edits[t] ?? {}) } };
    if (raw === "" || !Number.isFinite(v) || v === def) delete e[t][f]; else e[t][f] = v;
    if (Object.keys(e[t]).length === 0) delete e[t];
    set({ edits: e, result: null, job: null });
  };
  const inv = (t: string) => s.inventory[t] ?? d.installed_inventory?.[t] ?? 0;
  const slots = s.project.totalSlots ?? Number(d.system.Total_Slots ?? 32);
  const util = s.project.utility ?? Number(d.system.Utility_Lines_Total ?? 32);
  const tot = d.cards.map((r) => {
    const n = inv(String(r.Card_Type));
    const cls = String(r.Resource_Class), ch = num(eff(r, "Channels_per_Card"));
    return { Card_Type: r.Card_Type, Installed: n, Slots: n * num(eff(r, "Slots_per_Card")), Channels: n * ch,
      Supply_A: cls === "DPS" ? Math.round(n * ch * num(eff(r, "Ch_Max_Current_A")) * 10) / 10 : null, Class: cls };
  });
  const used = tot.reduce((a, r) => a + r.Slots, 0);
  const analog = tot.filter((r) => String(r.Class).startsWith("ANALOG"));
  const supply = tot.filter((r) => r.Supply_A !== null);
  return (
    <>
      <Panel title="Card capacities" right={<Assumption />}>
        <p className="mb-2 text-xs text-slate-400">Edit assumed capacities. These are engineering assumptions, not V93000 specifications. Changed values are sent as overrides; blank cells do not apply to that card.</p>
        <div className="overflow-auto">
          <table className="w-full text-left text-xs"><thead className="text-slate-400"><tr><th className="px-2 py-1">Card_Type</th><th className="px-2 py-1">Resource_Class</th>{fields.map((f) => <th key={f} className="px-2 py-1">{f}</th>)}</tr></thead>
            <tbody>{d.cards.map((r) => {
              const t = String(r.Card_Type);
              return (
                <tr key={t} className="border-t border-line"><td className="px-2 py-1">{t}</td><td className="px-2 py-1">{String(r.Resource_Class)}</td>
                  {fields.map((f) => (
                    <td key={f} className="px-2 py-1">{r[f] === null ? "–" :
                      <input aria-label={`${t} ${f}`} type="number" className={inputCls + " !w-24"} value={String(eff(r, f))} onChange={(e) => setEdit(t, f, e.target.value, num(r[f]))} />}</td>
                  ))}</tr>
              );
            })}</tbody></table>
        </div>
      </Panel>
      <Panel title="Installed inventory (used in the Installed scenario)" right={<Assumption />}>
        <div className="grid gap-3 grid-cols-2 md:grid-cols-4">
          {d.cards.map((r) => { const t = String(r.Card_Type); return (
            <label key={t} className="text-sm">{t}<input aria-label={`${t} count`} type="number" min={0} max={64} className={inputCls} value={inv(t)}
              onChange={(e) => set({ inventory: { ...s.inventory, [t]: Math.min(64, Math.max(0, Math.round(Number(e.target.value) || 0))) }, result: null, job: null })} /></label>); })}
        </div>
        <div className="mt-3 grid gap-3 md:grid-cols-2">
          <label className="text-sm">Total tester slots<input aria-label="Total tester slots" type="number" min={1} max={128} className={inputCls} value={slots}
            onChange={(e) => set({ project: { ...s.project, totalSlots: Math.min(128, Math.max(1, Math.round(Number(e.target.value) || 1))) }, result: null, job: null })} /></label>
          <label className="text-sm">Utility lines available<input aria-label="Utility lines" type="number" min={0} max={512} className={inputCls} value={util}
            onChange={(e) => set({ project: { ...s.project, utility: Math.min(512, Math.max(0, Math.round(Number(e.target.value) || 0))) }, result: null, job: null })} /></label>
        </div>
      </Panel>
      <Panel title="Installed inventory totals"><Table rows={tot.map(({ Class: _c, ...r }) => r)} />
        <p className="mt-2 text-sm">Slots occupied by installed inventory: <b>{used} / {slots}</b></p>
        <p className="text-sm text-slate-400">Supply capacity: {supply.map((r) => `${r.Card_Type} ${r.Supply_A} A`).join(", ")} · Analog channels: {analog.map((r) => `${r.Card_Type} ${r.Channels}`).join(", ")}</p>
      </Panel>
    </>
  );
}
