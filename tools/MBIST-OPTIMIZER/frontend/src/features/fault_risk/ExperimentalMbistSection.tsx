import { useEffect, useMemo, useState, type KeyboardEvent } from "react";
import { QueryState } from "../../components/Status";
import {
  formatProfileEvidence,
  formatProfileValue,
  isPmicMemoryId,
  listMemoryProfileGeometry,
  type MemoryProfileGeometry,
} from "../../services/memoryProfiles";
import type { ExperimentalMbistEvent, ExperimentalMbistReport } from "../../types/experimentalMbistEvents";
import { MemoryEventDonut } from "./MemoryEventDonut";

const ALL = "all";

function countText(value: number): string {
  return value.toLocaleString("en-US");
}

function eventRowProps(selected: boolean, onSelect: () => void, selectedClass: string, idleClass: string) {
  return {
    tabIndex: 0,
    role: "button" as const,
    "aria-pressed": selected,
    onClick: onSelect,
    onKeyDown: (event: KeyboardEvent<HTMLTableRowElement>) => {
      if (event.key !== "Enter" && event.key !== " ") return;
      event.preventDefault();
      onSelect();
    },
    className: `cursor-pointer focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-inset focus-visible:ring-accent ${selected ? selectedClass : idleClass}`,
  };
}

const DIE_SEPARATOR = "\u001f";

type FilterOption = { value: string; label: string };

function uniqueSorted(values: string[]): string[] {
  return [...new Set(values)].sort((left, right) => left.localeCompare(right, undefined, { numeric: true }));
}

function namedOptions(values: string[]): FilterOption[] {
  return values.map((value) => ({ value, label: value }));
}

function dieIdentity(lot: string, wafer: number | string, die: string): string {
  return `${lot}${DIE_SEPARATOR}${wafer}${DIE_SEPARATOR}${die}`;
}

function parseDieIdentity(value: string): { lotId: string; waferId: string; dieId: string } | null {
  const [lotId, waferId, dieId] = value.split(DIE_SEPARATOR);
  if (!lotId || !waferId || !dieId) return null;
  return { lotId, waferId, dieId };
}

function dieChoices(events: ExperimentalMbistEvent[]): FilterOption[] {
  const seen = new Map<string, { lotId: string; waferId: string; dieId: string }>();
  for (const event of events) {
    const value = dieIdentity(event.lot_id, event.wafer_id, event.die_id);
    if (!seen.has(value)) {
      seen.set(value, { lotId: event.lot_id, waferId: String(event.wafer_id), dieId: event.die_id });
    }
  }
  const rows = [...seen.entries()].sort(
    (left, right) =>
      left[1].dieId.localeCompare(right[1].dieId) ||
      left[1].lotId.localeCompare(right[1].lotId) ||
      left[1].waferId.localeCompare(right[1].waferId, undefined, { numeric: true }),
  );
  const dieCounts = new Map<string, number>();
  for (const [, row] of rows) {
    dieCounts.set(row.dieId, (dieCounts.get(row.dieId) ?? 0) + 1);
  }
  return rows.map(([value, row]) => ({
    value,
    label: (dieCounts.get(row.dieId) ?? 0) > 1 ? `${row.dieId} (${row.lotId} / ${row.waferId})` : row.dieId,
  }));
}

function rollupMemories(events: ExperimentalMbistEvent[]) {
  const grouped = new Map<string, ExperimentalMbistEvent[]>();
  for (const event of events) {
    const rows = grouped.get(event.memory_id) ?? [];
    rows.push(event);
    grouped.set(event.memory_id, rows);
  }
  return [...grouped.values()]
    .map((rows) => ({
      memory_id: rows[0].memory_id,
      memory_type: rows[0].memory_type,
      words: rows[0].words,
      word_width: rows[0].word_width,
      injected_event_count: rows.length,
      distinct_die_count: new Set(rows.map((row) => row.die_id)).size,
      distinct_fault_class_count: new Set(rows.map((row) => row.fault_class)).size,
    }))
    .sort((left, right) => right.injected_event_count - left.injected_event_count || left.memory_id.localeCompare(right.memory_id));
}

function eventProfileId(event: ExperimentalMbistEvent): string | null {
  // Use only exact PMIC instance IDs. Never fall back to the event's type or normalize its ID.
  return isPmicMemoryId(event.memory_id) && event.memory_id !== event.memory_type ? event.memory_id : null;
}

export function ExperimentalMbistSection({
  report,
  loading,
  error,
}: {
  report: ExperimentalMbistReport | null;
  loading: boolean;
  error: string | null;
}) {
  const [dieKey, setDieKey] = useState(ALL);
  const [lotId, setLotId] = useState(ALL);
  const [waferId, setWaferId] = useState(ALL);
  const [memoryId, setMemoryId] = useState(ALL);
  const [faultClass, setFaultClass] = useState(ALL);
  const [selectedEventId, setSelectedEventId] = useState("");
  const [profiles, setProfiles] = useState<ReadonlyMap<string, MemoryProfileGeometry>>(() => new Map());
  const hasProfileCandidates = report?.events.some((event) => eventProfileId(event) !== null) ?? false;

  useEffect(() => {
    if (!hasProfileCandidates) return;
    const request = new AbortController();
    void listMemoryProfileGeometry(request.signal).then(
      (metadata) => { if (!request.signal.aborted) setProfiles(metadata); },
      () => { /* Catalog enrichment is optional; the event report is unaffected. */ },
    );
    return () => request.abort();
  }, [hasProfileCandidates]);

  const lotOptions = useMemo(
    () => (report ? namedOptions(uniqueSorted(report.events.map((event) => event.lot_id))) : []),
    [report],
  );
  const waferOptions = useMemo(() => {
    if (!report) return [];
    const source = lotId === ALL ? report.events : report.events.filter((event) => event.lot_id === lotId);
    return namedOptions(uniqueSorted(source.map((event) => String(event.wafer_id))));
  }, [report, lotId]);
  const dieOptions = useMemo(() => {
    if (!report) return [];
    const source = report.events.filter((event) => {
      if (lotId !== ALL && event.lot_id !== lotId) return false;
      if (waferId !== ALL && String(event.wafer_id) !== waferId) return false;
      return true;
    });
    return dieChoices(source);
  }, [report, lotId, waferId]);

  useEffect(() => {
    if (waferId !== ALL && !waferOptions.some((option) => option.value === waferId)) {
      setWaferId(ALL);
    }
  }, [waferId, waferOptions]);

  useEffect(() => {
    if (dieKey !== ALL && !dieOptions.some((option) => option.value === dieKey)) {
      setDieKey(ALL);
    }
  }, [dieKey, dieOptions]);

  const filtered = useMemo(() => {
    if (!report) {
      return [];
    }
    const selectedDie = dieKey === ALL ? null : parseDieIdentity(dieKey);
    return report.events.filter((event) => {
      if (lotId !== ALL && event.lot_id !== lotId) return false;
      if (waferId !== ALL && String(event.wafer_id) !== waferId) return false;
      if (
        selectedDie &&
        (event.lot_id !== selectedDie.lotId || String(event.wafer_id) !== selectedDie.waferId || event.die_id !== selectedDie.dieId)
      ) {
        return false;
      }
      if (memoryId !== ALL && event.memory_id !== memoryId) return false;
      if (faultClass !== ALL && event.fault_class !== faultClass) return false;
      return true;
    });
  }, [report, dieKey, lotId, waferId, memoryId, faultClass]);

  useEffect(() => {
    if (selectedEventId && !filtered.some((event) => event.event_id === selectedEventId)) {
      setSelectedEventId("");
    }
  }, [filtered, selectedEventId]);

  const selected = filtered.find((event) => event.event_id === selectedEventId) ?? null;
  const memories = useMemo(() => rollupMemories(filtered), [filtered]);
  const memoryPalette = useMemo(
    () => (report ? uniqueSorted(report.events.map((event) => event.memory_id)) : []),
    [report],
  );

  return (
    <>
      {report ? (
        <MemoryEventDonut
          memories={memories}
          total={filtered.length}
          selectedMemoryId={memoryId === ALL ? null : memoryId}
          paletteIds={memoryPalette}
          onSelect={setMemoryId}
          onClear={() => setMemoryId(ALL)}
        />
      ) : null}
      <section className="space-y-3">
        <div>
          <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-400">Failure analysis</h2>
          <p className="mt-1 text-xs text-slate-400">
            Synthetic injected events. A March name is a scenario label, not a detection result.
          </p>
        </div>
        {!report ? (
          <QueryState loading={loading} error={error} />
        ) : (
          <>
            <div className="grid grid-cols-1 gap-2 md:grid-cols-2 lg:grid-cols-5">
              <Filter
                label="Lot"
                value={lotId}
                options={lotOptions}
                onChange={(next) => {
                  setLotId(next);
                  setWaferId(ALL);
                  setDieKey(ALL);
                }}
              />
              <Filter
                label="Wafer"
                value={waferId}
                options={waferOptions}
                onChange={(next) => {
                  setWaferId(next);
                  setDieKey(ALL);
                }}
              />
              <Filter label="Die" value={dieKey} options={dieOptions} onChange={setDieKey} />
              <Filter
                label="Memory"
                value={memoryId}
                options={namedOptions(uniqueSorted(report.events.map((event) => event.memory_id)))}
                onChange={setMemoryId}
              />
              <Filter
                label="Fault class"
                value={faultClass}
                options={namedOptions(uniqueSorted(report.events.map((event) => event.fault_class)))}
                onChange={setFaultClass}
              />
            </div>
            <p className="font-mono text-[11px] text-slate-500">
              {countText(filtered.length)} of {countText(report.summary.injected_events)} injected events
            </p>
            <div className="overflow-x-auto rounded-lg border border-line">
              <table className="w-full text-left text-xs">
                <thead className="bg-ink/70 text-[11px] uppercase tracking-wider text-slate-400">
                  <tr>
                    <th className="px-2 py-2 font-medium">Die ID</th>
                    <th className="px-2 py-2 font-medium">Lot / wafer</th>
                    <th className="px-2 py-2 font-medium">Memory</th>
                    <th className="px-2 py-2 font-medium">Fault class</th>
                    <th className="px-2 py-2 font-medium">March scenario</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line/40 font-mono text-[11px] text-slate-200">
                  {filtered.length === 0 ? (
                    <tr>
                      <td className="px-2 py-3 font-sans text-slate-400" colSpan={5}>
                        No injected events match the current filters.
                      </td>
                    </tr>
                  ) : (
                    filtered.map((row) => (
                      <tr
                        key={row.event_id}
                        {...eventRowProps(row.event_id === selectedEventId, () => setSelectedEventId(row.event_id), "bg-ink/80", "hover:bg-ink/40")}
                      >
                        <td className="px-2 py-1.5">{row.die_id}</td>
                        <td className="px-2 py-1.5">
                          {row.lot_id} / {row.wafer_id}
                        </td>
                        <EventMemoryCell event={row} profiles={profiles} />
                        <td className="px-2 py-1.5">{row.fault_class}</td>
                        <td className="px-2 py-1.5">{row.march_algorithm_name}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
            {selected ? <EventDetail event={selected} /> : null}
          </>
        )}
      </section>
    </>
  );
}

function EventMemoryCell({
  event,
  profiles,
}: {
  event: ExperimentalMbistEvent;
  profiles: ReadonlyMap<string, MemoryProfileGeometry>;
}) {
  const id = eventProfileId(event);
  const geometry = id === null ? undefined : profiles.get(id);
  return (
    <td className="px-2 py-1.5">
      {event.memory_id}
      {geometry ? (
        <div className="mt-1 font-sans text-slate-400" aria-label="Synthetic PMIC catalog metadata" role="group">
          <p>Synthetic PMIC catalog · no hardware measurements</p>
          <dl className="mt-1 grid grid-cols-2 gap-x-3 gap-y-1">
            {geometry.map(({ label, field }) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd className="font-mono text-slate-200">{formatProfileValue(field)}</dd>
                <dd>{formatProfileEvidence(field)}</dd>
                {field.reason && <dd>{field.reason}</dd>}
              </div>
            ))}
          </dl>
        </div>
      ) : null}
    </td>
  );
}

function EventDetail({ event }: { event: ExperimentalMbistEvent }) {
  return (
    <div className="rounded-lg border border-line bg-panel p-3 text-xs">
      <p className="font-mono text-slate-100">{event.event_id}</p>
      <p className="mt-1 text-slate-300">
        March scenario label: {event.march_algorithm_name}. This label is not a detection result.
      </p>
      <dl className="mt-2 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        <Detail label="Address" value={String(event.failure_address)} />
        <Detail label="Bit" value={String(event.failing_bit)} />
        <Detail label="Location" value={event.bit_location} />
        <Detail label="Aggressor" value={event.injected_aggressor_address == null ? "—" : String(event.injected_aggressor_address)} />
        <Detail label="Operation" value={event.march_operation} />
        <Detail label="Element" value={String(event.march_element_index)} />
        <Detail label="Expected" value={String(event.expected_state)} />
        <Detail label="Observed" value={String(event.observed_state)} />
      </dl>
      <p className="mt-2 font-mono text-[11px] text-slate-400">
        {event.event_status} · {event.detection_claim} · {event.provenance} · {event.physical_silicon_qualification}
      </p>
    </div>
  );
}

function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-[11px] uppercase tracking-wide text-slate-500">{label}</dt>
      <dd className="mt-0.5 font-mono text-slate-200">{value}</dd>
    </div>
  );
}

function Filter({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: FilterOption[];
  onChange: (value: string) => void;
}) {
  return (
    <label className="block min-w-0 text-[11px] text-slate-400">
      {label}
      <select
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="mt-1 w-full rounded border border-line bg-ink px-2 py-1 text-xs text-slate-100"
      >
        <option value={ALL}>All</option>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  );
}
