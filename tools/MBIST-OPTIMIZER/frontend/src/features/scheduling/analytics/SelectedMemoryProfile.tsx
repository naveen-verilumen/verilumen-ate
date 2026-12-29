import { X } from "lucide-react";
import { useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import {
  fetchMemoryProfileDetail,
  formatProfileValue,
  type CatalogField,
  type CatalogRecord,
  type MemoryProfileDetail,
} from "../../../services/memoryProfiles";

type ProfileState =
  | { status: "loading" | "unavailable" }
  | { status: "ready"; detail: MemoryProfileDetail };

export function SelectedMemoryProfile({ memoryId, taskId, isParent, onDismiss }: {
  memoryId: string;
  taskId: string;
  isParent: boolean;
  onDismiss: () => void;
}) {
  const [state, setState] = useState<ProfileState>({ status: "loading" });
  const dialogRef = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  useLayoutEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    const trigger = document.activeElement;
    dialog.showModal();
    return () => {
      dialog.close();
      if (trigger instanceof HTMLElement && trigger.isConnected) trigger.focus({ preventScroll: true });
    };
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void fetchMemoryProfileDetail(memoryId, controller.signal).then(
      (detail) => {
        if (controller.signal.aborted) return;
        setState(detail ? { status: "ready", detail } : { status: "unavailable" });
      },
      () => {
        if (!controller.signal.aborted) setState({ status: "unavailable" });
      },
    );
    return () => controller.abort();
  }, [memoryId]);

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault();
        onDismiss();
      }}
      className="m-auto max-h-[90dvh] w-[calc(100%_-_2rem)] max-w-5xl overflow-y-auto rounded-xl border border-line bg-panel p-0 text-xs text-slate-100 shadow-2xl backdrop:bg-ink/80"
    >
      <header className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-line bg-panel px-4 py-3 sm:px-5">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <h3 id={titleId} className="break-all text-xl font-semibold">
              {isParent ? "Parent memory profile" : "Memory profile"}: {memoryId}
            </h3>
            <span className="rounded-full border border-accent/30 bg-accent/10 px-2 py-0.5 font-medium text-accent">
              Synthetic catalog
            </span>
          </div>
          {isParent && <p className="mt-1 break-words font-mono text-slate-300">Scheduled task: {taskId}</p>}
        </div>
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Close memory profile"
          className="shrink-0 rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white focus-visible:outline focus-visible:outline-accent"
        >
          <X className="h-5 w-5" aria-hidden="true" />
        </button>
      </header>
      <div className="p-3 sm:p-4" aria-busy={state.status === "loading"}>
        {state.status === "ready" ? <ProfileContents detail={state.detail} /> : (
          <p role="status" className="text-slate-400">
            {state.status === "loading" ? "Loading catalog metadata…" : "Catalog metadata unavailable for this memory."}
          </p>
        )}
      </div>
    </dialog>
  );
}

const OVERVIEW_FIELDS = {
  memory_type: "Memory type", word_width: "Width", words: "Depth", capacity_bits: "Capacity", test_clock: "Test clock",
};
const ARCHITECTURE_FIELDS = {
  controller_id: "Controller ID", power_domain_id: "Power domain",
  functional_ports: "Functional ports", test_ports: "Test ports",
};
const TIMING_FIELDS = { duration: "Duration", total_cycles: "Cycles", background_count: "Backgrounds" };
const POWER_FIELDS = {
  active_power: "Active power", leakage_power: "Leakage", nominal_voltage: "Voltage",
  peak_current: "Peak current", power_density: "Power density",
};

function ProfileContents({ detail }: { detail: MemoryProfileDetail }) {
  return (
    <div className="space-y-3">
      <ProfileSection title="Memory Overview">
        <MetricGrid record={detail.memory} fields={OVERVIEW_FIELDS} cards />
      </ProfileSection>
      <ProfileSection title="Architecture">
        <MetricGrid record={detail.memory} fields={ARCHITECTURE_FIELDS} columns={4} />
      </ProfileSection>
      <ProfileSection title="Timing & Power">
        <div className="grid gap-2 md:grid-cols-2">
          <RecordMetrics
            title="March SS timing"
            records={detail.timing.filter((record) => record.algorithm_id?.value === "MARCH_SS")}
            fields={TIMING_FIELDS}
            labelKey="model_id"
            empty="No March SS timing available."
          />
          <RecordMetrics
            title="Power characteristics"
            records={detail.powerProfiles}
            fields={POWER_FIELDS}
            labelKey="test_mode"
            empty="No power characteristics available."
          />
        </div>
      </ProfileSection>
    </div>
  );
}

function ProfileSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="min-w-0 space-y-2 rounded-lg border border-line p-3">
      <h4 className="font-semibold uppercase tracking-wide text-slate-300">{title}</h4>
      {children}
    </section>
  );
}

function isKnown(field: CatalogField | undefined): field is CatalogField {
  return field?.availability === "KNOWN";
}

function MetricGrid({ record, fields, cards = false, columns = cards ? 5 : 3 }: {
  record: CatalogRecord;
  fields: Record<string, string>;
  cards?: boolean;
  columns?: 3 | 4 | 5;
}) {
  const metrics = Object.entries(fields).filter(([key]) => isKnown(record[key]));
  if (!metrics.length) return <p className="text-muted">No values available.</p>;
  const gridCols =
    columns === 5
      ? "grid-cols-2 sm:grid-cols-3 md:grid-cols-5"
      : columns === 4
      ? "grid-cols-2 md:grid-cols-4"
      : "grid-cols-2 sm:grid-cols-3";
  return (
    <dl className={`grid ${gridCols} ${cards ? "gap-2" : "gap-x-3 gap-y-2"}`}>
      {metrics.map(([key, label]) => (
        <div key={key} className={cards ? "min-w-0 rounded-lg border border-line bg-field px-3 py-2" : "min-w-0"}>
          <dt className="text-muted">{label}</dt>
          <dd className={`mt-0.5 break-words font-mono tabular-nums ${cards ? "text-lg font-semibold text-accent" : "text-sm text-slate-100"}`}>
            {formatProfileValue(record[key])}
          </dd>
        </div>
      ))}
    </dl>
  );
}

function RecordMetrics({ title, records, fields, labelKey, empty }: {
  title: string;
  records: readonly CatalogRecord[];
  fields: Record<string, string>;
  labelKey: string;
  empty: string;
}) {
  const available = records.filter((record) => Object.keys(fields).some((key) => isKnown(record[key])));
  return (
    <div className="min-w-0 space-y-2 rounded-lg bg-field p-2.5">
      <h5 className="font-semibold text-slate-200">{title}</h5>
      {available.length ? available.map((record, index) => (
        <div key={index} className="space-y-1.5">
          {(available.length > 1 || labelKey === "test_mode") && isKnown(record[labelKey]) && (
            <p className="break-words font-mono text-muted">{formatProfileValue(record[labelKey])}</p>
          )}
          <MetricGrid record={record} fields={fields} />
        </div>
      )) : <p className="text-muted">{empty}</p>}
    </div>
  );
}

