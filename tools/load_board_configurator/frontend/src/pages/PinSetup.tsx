import { useState } from "react";
import type { Row, Validate } from "../api";
import { Badge, Panel, btnCls, inputCls } from "../ui";

/** Which file column feeds which field, and everything that was changed or guessed. */
export function Mapping({ v, busy, onApply }: { v: Validate; busy: boolean; onApply: (m: Record<string, string>, sheet: string) => void }) {
  const rep = v.report!;
  const start = () => Object.fromEntries(rep.mapping.map((m) => [m.field, m.column ?? ""]));
  const [map, setMap] = useState<Record<string, string>>(start);
  const [open, setOpen] = useState(rep.needs_mapping);
  const [sheet, setSheet] = useState(rep.sheet);
  return (
    <Panel title="Column mapping and data quality" right={rep.needs_mapping ? <Badge kind="fail">please confirm the mapping</Badge> : <Badge kind="pass">columns recognised</Badge>}>
      <p className="text-xs text-slate-400">Sheet {rep.sheet}, header on row {rep.header_row}, {rep.rows_read} rows read, {rep.rows_dropped} removed.</p>
      {[...rep.inferred.map((t) => ({ t, k: "warn" as const, l: "guessed" })), ...rep.notes.map((t) => ({ t, k: "cyan" as const, l: "note" }))].map((x, i) =>
        <div key={i} className="mt-1 text-xs"><Badge kind={x.k}>{x.l}</Badge> {x.t}</div>)}
      <button className={btnCls + " mt-3"} onClick={() => setOpen(!open)}>{open ? "Hide mapping" : "Change mapping"}</button>
      {open && (
        <div className="mt-3 grid gap-2 md:grid-cols-3">
          {rep.sheets.length > 1 && (
            <label className="text-xs">Sheet
              <select className={inputCls} value={sheet} onChange={(e) => setSheet(e.target.value)}>{rep.sheets.map((c) => <option key={c}>{c}</option>)}</select></label>
          )}
          {rep.mapping.map((m) => (
            <label key={m.field} className="text-xs">{m.field}{m.confirm && <span className="text-warn"> (guess, please check)</span>}
              <select className={inputCls} value={map[m.field]} onChange={(e) => setMap({ ...map, [m.field]: e.target.value })}>
                <option value="">(not in the file)</option>
                {[...new Set(rep.columns.filter(Boolean))].map((c) => <option key={c} value={c}>{c}</option>)}
              </select></label>
          ))}
          <div className="md:col-span-3"><button className={btnCls} disabled={busy || (sheet === rep.sheet && !map.Pin_Name)} onClick={() => onApply(sheet === rep.sheet ? map : start(), sheet)}>Confirm mapping</button></div>
        </div>
      )}
    </Panel>
  );
}

const COLS = ["Rail_Name", "Voltage_V", "Max_Current_A", "Ball_Count", "Low_Noise"];

/** Power rails for a list that came without them. */
export function Rails({ v, busy, onSave }: { v: Validate; busy: boolean; onSave: (rails: Row[] | null, useDemo: boolean) => void }) {
  const first = v.rails_source === "user" ? v.rails ?? [] : v.report?.suggested_rails ?? [];
  const blank: Row = { Rail_Name: "", Voltage_V: "", Max_Current_A: "", Ball_Count: "", Low_Noise: "N" };
  const [rows, setRows] = useState<Row[]>(first.length ? first : [blank]);
  const edit = (i: number, k: string, val: string) => setRows(rows.map((r, j) => (j === i ? { ...r, [k]: val } : r)));
  return (
    <Panel title="Power rails" right={v.rails_source === "missing" ? <Badge kind="fail">rails not provided</Badge> : v.rails_source === "user" ? <Badge kind="pass">entered by you</Badge> : <Badge kind="warn">demo rails, not for this device</Badge>}>
      <p className="mb-2 text-xs text-slate-400">This file has no rails for its device. Without them, pins and sites are still checked but power is not. Enter the rails here, or add a Rails sheet to your Excel file.</p>
      <table className="w-full text-xs"><thead className="text-slate-400"><tr>{COLS.map((c) => <th key={c} className="px-1 text-left">{c}</th>)}<th /></tr></thead>
        <tbody>{rows.map((r, i) => (
          <tr key={i}>{COLS.map((c) => <td key={c} className="p-1"><input aria-label={`rail ${i + 1} ${c}`} className={inputCls} value={String(r[c] ?? "")} onChange={(e) => edit(i, c, e.target.value)} /></td>)}
            <td><button className={btnCls} aria-label={`remove rail ${i + 1}`} disabled={rows.length === 1} onClick={() => setRows(rows.filter((_, j) => j !== i))}>×</button></td></tr>
        ))}</tbody></table>
      <div className="mt-2 flex flex-wrap gap-2">
        <button className={btnCls} onClick={() => setRows([...rows, blank])}>Add rail</button>
        <button className={btnCls} disabled={busy} onClick={() => onSave(rows, false)}>Save rails</button>
        <button className={btnCls} disabled={busy} onClick={() => onSave(null, true)}>Use demo rails (not for this device)</button>
      </div>
    </Panel>
  );
}
