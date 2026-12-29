export const DEFAULT_ARCHITECTURE_VERSION = "PMIC-7A-SYNTH-V1.2";
export const DEFAULT_DATASET_VERSION = "1.0.0-generated-v1.2";
const ARCHITECTURE_VERSION = DEFAULT_ARCHITECTURE_VERSION;
const DATASET_VERSION = DEFAULT_DATASET_VERSION;
const PROFILE_MEMORIES = memoryProfilesEndpoint(ARCHITECTURE_VERSION, DATASET_VERSION);

export function memoryProfilesEndpoint(architectureVersion: string, datasetVersion: string): string {
  return `/api/memory-profiles/${encodeURIComponent(architectureVersion)}/${encodeURIComponent(datasetVersion)}/memories`;
}

const FIELDS = [
  { key: "memory_type", label: "Memory type", kind: "string" },
  { key: "word_width", label: "Width", kind: "number" },
  { key: "words", label: "Depth", kind: "number" },
  { key: "capacity_bits", label: "Capacity", kind: "number" },
] as const;

const PROVENANCE = {
  SYNTHETIC: "Synthetic model",
  ENGINEERING_SPECIFIED: "Engineering-specified",
  HARDWARE_MEASURED: "Hardware-measured",
  HARDWARE_VERIFIED: "Hardware-verified",
  UNKNOWN: "Unknown provenance",
} as const;

const AVAILABILITY = { KNOWN: "Known", UNKNOWN: "Unknown", CONFLICT: "Conflicting sources" } as const;
const UNITS: Record<string, string> = {
  "bit/word": "bits/word", word: "words", bit: "bits", cycle: "cycles",
  port: "ports", bank: "banks", background: "backgrounds", us: "µs",
};

type SourceReference = { path: string; locator: string; source_unit: string | null };

export type CatalogField = {
  value: unknown;
  unit: string | null;
  availability: keyof typeof AVAILABILITY;
  provenance: keyof typeof PROVENANCE;
  reason: string | null;
  sources: readonly SourceReference[];
};

export type CatalogRecord = Readonly<Record<string, CatalogField>>;
export type MemoryProfileGeometry = ReadonlyArray<{ label: string; field: CatalogField }>;
export type DiscoveredSupplyInfo = {
  supplyId: string;
  memoryCount: number;
  controllers: string[];
  presetLimitsMw: number[];
};
export type MemoryProfileDetail = {
  memory: CatalogRecord;
  architecture: CatalogRecord;
  controller: CatalogRecord | null;
  algorithms: Readonly<Record<string, CatalogRecord>>;
  timing: readonly CatalogRecord[];
  powerProfiles: readonly CatalogRecord[];
};

export function formatProfileValue(field: CatalogField): string {
  if (field.value === null) return "—";
  const value = typeof field.value === "boolean" ? (field.value ? "Yes" : "No")
    : Array.isArray(field.value) && field.value.every((entry) => typeof entry === "string")
      ? (field.value.join(", ") || "None declared")
    : typeof field.value === "object" ? JSON.stringify(field.value)
    : String(field.value);
  const unit = field.unit && (field.value === 1 ? field.unit : (UNITS[field.unit] ?? field.unit));
  return `${value}${unit ? ` ${unit}` : ""}`;
}

export function formatProfileEvidence(field: CatalogField): string {
  return `${AVAILABILITY[field.availability]} · ${PROVENANCE[field.provenance]}`;
}

// The published PMIC inventory uses MEM_ instance IDs, not memory-type labels.
export function isPmicMemoryId(value: unknown): value is string {
  return typeof value === "string" && /^MEM_[A-Z0-9_]+$/.test(value);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function isSourceReference(value: unknown): value is SourceReference {
  return isRecord(value) && typeof value.path === "string" && typeof value.locator === "string"
    && (value.source_unit === null || typeof value.source_unit === "string");
}

function parseField(raw: unknown): CatalogField | null {
  if (
    !isRecord(raw) ||
    typeof raw.availability !== "string" || !Object.hasOwn(AVAILABILITY, raw.availability) ||
    typeof raw.provenance !== "string" || !Object.hasOwn(PROVENANCE, raw.provenance) ||
    (raw.unit !== null && typeof raw.unit !== "string") ||
    (raw.reason !== null && typeof raw.reason !== "string") ||
    (raw.availability === "KNOWN"
      ? raw.value == null || (typeof raw.value === "number" && !Number.isFinite(raw.value))
      : raw.value !== null)
  ) return null;
  return {
    value: raw.value, unit: raw.unit, reason: raw.reason,
    availability: raw.availability as keyof typeof AVAILABILITY,
    provenance: raw.provenance as keyof typeof PROVENANCE,
    sources: Array.isArray(raw.sources) ? raw.sources.filter(isSourceReference) : [],
  };
}

function parseGeometry(record: unknown): { memoryId: string; fields: MemoryProfileGeometry } | null {
  if (!isRecord(record)) return null;
  const identity = parseField(record.memory_id);
  if (identity?.availability !== "KNOWN" || typeof identity.value !== "string") return null;

  const fields: { label: string; field: CatalogField }[] = [];
  for (const { key, label, kind } of FIELDS) {
    const field = parseField(record[key]);
    if (!field || (field.availability === "KNOWN" && typeof field.value !== kind)) return null;
    fields.push({ label, field });
  }
  return { memoryId: identity.value, fields };
}

function parseRecord(raw: unknown): CatalogRecord | null {
  if (!isRecord(raw)) return null;
  const fields: [string, CatalogField][] = [];
  for (const [key, value] of Object.entries(raw)) {
    const field = parseField(value);
    if (!field) return null;
    fields.push([key, field]);
  }
  return fields.length ? Object.fromEntries(fields) : null;
}

function parseRows(raw: unknown): CatalogRecord[] | null {
  if (!Array.isArray(raw)) return null;
  const rows = raw.map(parseRecord);
  return rows.every((row) => row !== null) ? rows : null;
}

export async function fetchMemoryProfileDetail(memoryId: string, signal: AbortSignal): Promise<MemoryProfileDetail | null> {
  const response = await fetch(`${PROFILE_MEMORIES}/${encodeURIComponent(memoryId)}?include_catalog=true`, { signal });
  if (!response.ok) return null;
  const result: unknown = await response.json();
  if (!isRecord(result) || !isRecord(result.algorithms)) return null;
  const memory = parseRecord(result.memory);
  const architecture = parseRecord(result.architecture);
  const controller = parseRecord(result.controller);
  const timing = parseRows(result.timing);
  const powerProfiles = parseRows(result.power_profiles);
  if (
    memory?.memory_id?.value !== memoryId ||
    architecture?.architecture_version?.value !== ARCHITECTURE_VERSION ||
    architecture?.dataset_version?.value !== DATASET_VERSION ||
    (result.controller !== null && !controller) || !timing || !powerProfiles
  ) return null;
  const algorithms: [string, CatalogRecord][] = [];
  for (const [id, raw] of Object.entries(result.algorithms)) {
    const record = parseRecord(raw);
    if (record?.algorithm_id?.value !== id) return null;
    algorithms.push([id, record]);
  }
  return { memory, architecture, controller, algorithms: Object.fromEntries(algorithms), timing, powerProfiles };
}

export async function listMemoryProfileGeometry(signal: AbortSignal): Promise<ReadonlyMap<string, MemoryProfileGeometry>> {
  const profiles = new Map<string, MemoryProfileGeometry>();
  const response = await fetch(PROFILE_MEMORIES, { signal });
  if (!response.ok) return profiles;
  const result: unknown = await response.json();
  if (!Array.isArray(result)) return profiles;

  const seen = new Set<string>();
  for (const record of result) {
    const geometry = parseGeometry(record);
    if (!geometry || !isPmicMemoryId(geometry.memoryId)) continue;
    if (seen.has(geometry.memoryId)) {
      profiles.delete(geometry.memoryId);
      continue;
    }
    seen.add(geometry.memoryId);
    profiles.set(geometry.memoryId, geometry.fields);
  }
  return profiles;
}

export function computeSupplyPresetLimits(
  controllerPowers: ReadonlyArray<{ active: readonly number[]; leakage: readonly number[] }>,
): number[] {
  if (controllerPowers.length === 0) {
    return [];
  }
  let totalLeak = 0;
  let sumMaxActive = 0;
  let sumMaxDelta = 0;
  let hasAnyActive = false;

  for (const cp of controllerPowers) {
    if (cp.active.length === 0) continue;
    hasAnyActive = true;
    sumMaxActive += Math.max(...cp.active);
    let maxDelta = 0;
    cp.active.forEach((act, idx) => {
      const leak = cp.leakage[idx] ?? 0;
      totalLeak += leak;
      maxDelta = Math.max(maxDelta, act - leak);
    });
    sumMaxDelta += maxDelta;
  }

  if (!hasAnyActive) {
    return [];
  }
  const peakTotal = totalLeak > 0 ? totalLeak + sumMaxDelta : sumMaxActive;
  const preset = Number(peakTotal.toFixed(2));
  return Number.isFinite(preset) && preset > 0 ? [preset] : [];
}

export function extractDiscoveredSupplies(rawMemories: unknown): DiscoveredSupplyInfo[] {
  if (!Array.isArray(rawMemories)) {
    return [];
  }
  const bySupply = new Map<
    string,
    {
      count: number;
      controllers: Set<string>;
      byCtrlPower: Map<string, { active: number[]; leakage: number[] }>;
    }
  >();

  for (const item of rawMemories) {
    if (!isRecord(item)) continue;
    const domField = item.power_domain_id;
    const supplyId = isRecord(domField) && typeof domField.value === "string" ? domField.value.trim() : "";
    if (!supplyId) continue;
    const ctrlField = item.controller_id;
    const ctrlId = isRecord(ctrlField) && typeof ctrlField.value === "string" ? ctrlField.value.trim() : "UNASSIGNED";

    const entry = bySupply.get(supplyId) ?? {
      count: 0,
      controllers: new Set<string>(),
      byCtrlPower: new Map<string, { active: number[]; leakage: number[] }>(),
    };
    entry.count += 1;
    if (ctrlId !== "UNASSIGNED") entry.controllers.add(ctrlId);

    const actField = item.active_power_mw;
    const leakField = item.leakage_power_mw;
    if (isRecord(actField) && typeof actField.value === "number") {
      const cp = entry.byCtrlPower.get(ctrlId) ?? { active: [], leakage: [] };
      cp.active.push(actField.value);
      cp.leakage.push(isRecord(leakField) && typeof leakField.value === "number" ? leakField.value : 0);
      entry.byCtrlPower.set(ctrlId, cp);
    }
    bySupply.set(supplyId, entry);
  }

  return [...bySupply.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([supplyId, info]) => ({
      supplyId,
      memoryCount: info.count,
      controllers: [...info.controllers].sort(),
      presetLimitsMw: computeSupplyPresetLimits([...info.byCtrlPower.values()]),
    }));
}

export async function fetchDiscoveredSupplies(
  architectureVersion: string = DEFAULT_ARCHITECTURE_VERSION,
  datasetVersion: string = DEFAULT_DATASET_VERSION,
  signal?: AbortSignal,
): Promise<DiscoveredSupplyInfo[]> {
  const endpoint = memoryProfilesEndpoint(architectureVersion, datasetVersion);
  const response = await fetch(endpoint, { signal });
  if (!response.ok) {
    throw new Error(`Failed to load power supply inventory (${response.status})`);
  }
  const data = (await response.json()) as unknown;
  const base = extractDiscoveredSupplies(data);
  if (!Array.isArray(data) || base.length === 0) {
    return base;
  }

  const memEntries: Array<{ memId: string; supplyId: string; ctrlId: string }> = [];
  for (const item of data) {
    if (!isRecord(item)) continue;
    const memId = isRecord(item.memory_id) && typeof item.memory_id.value === "string" ? item.memory_id.value.trim() : "";
    const supplyId =
      isRecord(item.power_domain_id) && typeof item.power_domain_id.value === "string"
        ? item.power_domain_id.value.trim()
        : "";
    const ctrlId =
      isRecord(item.controller_id) && typeof item.controller_id.value === "string"
        ? item.controller_id.value.trim()
        : "UNASSIGNED";
    if (memId && supplyId) memEntries.push({ memId, supplyId, ctrlId });
  }
  if (memEntries.length === 0) {
    return base;
  }

  const powerResults = await Promise.allSettled(
    memEntries.map(async ({ memId, supplyId, ctrlId }) => {
      const res = await fetch(`${endpoint}/${encodeURIComponent(memId)}?include_catalog=false`, { signal });
      if (!res.ok) return null;
      const detail = (await res.json()) as unknown;
      if (!isRecord(detail) || !Array.isArray(detail.power_profiles) || detail.power_profiles.length === 0) {
        return null;
      }
      const pp = detail.power_profiles[0];
      if (!isRecord(pp)) return null;
      const act = isRecord(pp.active_power) && typeof pp.active_power.value === "number" ? pp.active_power.value : null;
      const leak = isRecord(pp.leakage_power) && typeof pp.leakage_power.value === "number" ? pp.leakage_power.value : 0;
      return act !== null ? { supplyId, ctrlId, act, leak } : null;
    }),
  );

  const powersBySupply = new Map<string, Map<string, { active: number[]; leakage: number[] }>>();
  for (const settled of powerResults) {
    if (settled.status !== "fulfilled" || !settled.value) continue;
    const { supplyId, ctrlId, act, leak } = settled.value;
    const byCtrl = powersBySupply.get(supplyId) ?? new Map<string, { active: number[]; leakage: number[] }>();
    const entry = byCtrl.get(ctrlId) ?? { active: [], leakage: [] };
    entry.active.push(act);
    entry.leakage.push(leak);
    byCtrl.set(ctrlId, entry);
    powersBySupply.set(supplyId, byCtrl);
  }

  if (powersBySupply.size === 0) {
    return base;
  }

  return base.map((sup) => {
    const byCtrl = powersBySupply.get(sup.supplyId);
    if (!byCtrl || byCtrl.size === 0) return sup;
    return {
      ...sup,
      presetLimitsMw: computeSupplyPresetLimits([...byCtrl.values()]),
    };
  });
}
