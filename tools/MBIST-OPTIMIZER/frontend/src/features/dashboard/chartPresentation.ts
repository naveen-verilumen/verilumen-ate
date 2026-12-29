import { VL_COLORS } from "@verilumen/ui/chartTheme";

export const MEMORY_TYPE_COLORS: Record<string, string> = {
  SRAM_SP: VL_COLORS.cyan,
  SRAM_DP: VL_COLORS.green,
  RF_2P: VL_COLORS.violet,
  ROM: VL_COLORS.amber,
};

const UNLISTED_TYPE_COLORS = [VL_COLORS.navy, VL_COLORS.red, VL_COLORS.textSoft, VL_COLORS.muted];

export function memoryTypeColor(name: string, index = 0): string {
  return MEMORY_TYPE_COLORS[name] ?? UNLISTED_TYPE_COLORS[index % UNLISTED_TYPE_COLORS.length];
}
