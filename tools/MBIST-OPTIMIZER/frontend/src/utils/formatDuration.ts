/**
 * Presentation-only conversion of a duration into milliseconds.
 * Pass the unit stored with the value. The function multiplies once.
 */

export type TimeUnit = "ns" | "us" | "ms" | "s";

const TO_MILLISECONDS: Record<TimeUnit, number> = {
  ns: 1e-6,
  us: 1e-3,
  ms: 1,
  s: 1_000,
};

export const MISSING_DURATION = "—";

export function toMilliseconds(value: number, unit: TimeUnit): number {
  return value * TO_MILLISECONDS[unit];
}

export function formatDuration(value: number | null | undefined, unit: TimeUnit): string {
  if (typeof value !== "number" || !Number.isFinite(value)) return MISSING_DURATION;
  const milliseconds = toMilliseconds(value, unit);
  return `${formatMillisecondNumber(milliseconds)} ms`;
}

const UNIT_LABELS: Record<string, TimeUnit> = {
  ns: "ns",
  nanosecond: "ns",
  nanoseconds: "ns",
  us: "us",
  "µs": "us",
  "μs": "us",
  microsecond: "us",
  microseconds: "us",
  ms: "ms",
  millisecond: "ms",
  milliseconds: "ms",
  s: "s",
  sec: "s",
  second: "s",
  seconds: "s",
};

export function formatLabeledDuration(value: number | null | undefined, unitLabel: string): string {
  const unit = UNIT_LABELS[unitLabel.trim().toLowerCase()];
  if (unit) return formatDuration(value, unit);
  if (typeof value === "number" && Number.isFinite(value)) {
    return `${value.toLocaleString("en-US")} ${unitLabel}`;
  }
  return MISSING_DURATION;
}

export function formatStoredDuration(value: string | number | null | undefined, unit: TimeUnit): string {
  if (typeof value === "number") return formatDuration(value, unit);
  if (typeof value !== "string") return MISSING_DURATION;
  const trimmed = value.trim();
  if (trimmed === "" || trimmed === "(blank)") return MISSING_DURATION;
  return formatDuration(Number(trimmed), unit);
}

function formatMillisecondNumber(milliseconds: number): string {
  const text = milliseconds.toLocaleString("en-US", {
    maximumFractionDigits: 12,
    useGrouping: true,
  });
  const numeric = Number(text.replace(/,/g, ""));
  if (milliseconds !== 0 && numeric === 0) {
    return milliseconds.toLocaleString("en-US", {
      maximumFractionDigits: 12,
      minimumFractionDigits: 12,
      useGrouping: true,
    });
  }
  return text;
}
