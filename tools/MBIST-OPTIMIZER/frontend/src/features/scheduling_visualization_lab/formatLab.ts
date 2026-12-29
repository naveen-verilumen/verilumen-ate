import { VL_COLORS } from "@verilumen/ui/chartTheme";
import { formatDuration } from "../../utils/formatDuration";

export function formatMs(value: number | null | undefined): string {
  return formatDuration(value, "ms");
}

export function formatMw(value: number | null | undefined): string {
  if (typeof value !== "number" || !Number.isFinite(value)) return "—";
  return `${value.toLocaleString("en-US", { maximumFractionDigits: 3 })} mW`;
}

export function formatPercent(value: number): string {
  return `${(value * 100).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}%`;
}

export function sessionColor(sessionIndex: number): string {
  const slot = Math.max(sessionIndex - 1, 0);
  const hue = (slot * 137.508) % 360;
  return `hsl(${hue} 68% 64%)`;
}

export const CONTROLLER_COLORS: Record<string, string> = {
  CTRL_SRAM_0: VL_COLORS.cyan,
  CTRL_SRAM_1: VL_COLORS.green,
  CTRL_SEQ_0: VL_COLORS.amber,
  CTRL_ANA_0: VL_COLORS.violet,
};

export function controllerColor(controllerId: string): string {
  return CONTROLLER_COLORS[controllerId] ?? VL_COLORS.muted;
}
