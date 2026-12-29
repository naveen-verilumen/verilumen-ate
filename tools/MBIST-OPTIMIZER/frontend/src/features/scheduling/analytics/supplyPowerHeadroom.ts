import { DEFAULT_ARCHITECTURE_VERSION, type DiscoveredSupplyInfo } from "../../../services/memoryProfiles";
import type { PMICScheduleResponse, PowerLimitMode } from "../../../types/pmicScheduling";

export const PMIC_7A_DEFAULT_SUPPLY_LIMITS_MW: Readonly<Record<string, string>> = {
  VDD_AON: "2.0",
  VDD_CORE: "10.0",
  VDD_IO_ANA: "2.5",
};

/**
 * Return default supply inputs only for matching PMIC-7A-SYNTH-V1.2 supplies.
 * Other datasets start uncapped ({}).
 */
export function getDefaultSupplyInputsForDataset(
  architectureVersion: string,
  discoveredSupplies: readonly DiscoveredSupplyInfo[],
): Record<string, string> {
  if (architectureVersion !== DEFAULT_ARCHITECTURE_VERSION) {
    return {};
  }
  const defaults: Record<string, string> = {};
  for (const sup of discoveredSupplies) {
    const defVal = PMIC_7A_DEFAULT_SUPPLY_LIMITS_MW[sup.supplyId];
    if (defVal !== undefined) {
      defaults[sup.supplyId] = defVal;
    }
  }
  return defaults;
}

export interface ParsedSupplyPowerLimitsResult {
  globalLimitMw: number | null;
  supplyCapsMw: Record<string, number>;
  globalError: string | null;
  supplyErrors: Record<string, string>;
  hasAnyError: boolean;
}

export interface SupplyHeadroomRow {
  supplyId: string;
  controllers: string[];
  memoryCount: number;
  configuredLimitMw: number | null;
  scheduledPeakActiveMw: number;
  scheduledPeakTotalMw: number | null;
  remainingHeadroomMw: number | null;
  powerMode: PowerLimitMode;
}

/**
 * Validate Global Power Limit and optional per-supply limits.
 * Blank supply inputs mean uncapped; at least one positive limit must be set.
 */
export function parseAndValidateSupplyPowerLimits(
  globalPowerInput: string,
  supplyInputs: Record<string, string>,
): ParsedSupplyPowerLimitsResult {
  const supplyCapsMw: Record<string, number> = {};
  const supplyErrors: Record<string, string> = {};

  for (const [supplyId, rawVal] of Object.entries(supplyInputs)) {
    const trimmed = rawVal.trim();
    if (!trimmed) continue;
    const num = Number(trimmed);
    if (!Number.isFinite(num) || num <= 0) {
      supplyErrors[supplyId] = "Must be a positive number (mW).";
    } else {
      supplyCapsMw[supplyId] = num;
    }
  }

  const trimmedGlobal = globalPowerInput.trim();
  const hasSupplyCaps = Object.keys(supplyCapsMw).length > 0;
  let globalLimitMw: number | null = null;
  let globalError: string | null = null;

  if (!trimmedGlobal) {
    if (!hasSupplyCaps && Object.keys(supplyErrors).length === 0) {
      globalError = "Please enter a global power limit in mW (or set at least one power supply limit).";
    }
  } else {
    const num = Number(trimmedGlobal);
    if (!Number.isFinite(num) || num <= 0) {
      globalError = "Global power limit must be a positive number (e.g. 11.0).";
    } else {
      globalLimitMw = num;
    }
  }

  return {
    globalLimitMw,
    supplyCapsMw,
    globalError,
    supplyErrors,
    hasAnyError: Boolean(globalError) || Object.keys(supplyErrors).length > 0,
  };
}

/**
 * Build per-supply headroom rows from the completed schedule and backend headroom/peak maps.
 * Never invents headroom for uncapped supplies.
 */
export function buildSupplyHeadroomRows(
  discoveredSupplies: readonly DiscoveredSupplyInfo[],
  schedule: PMICScheduleResponse | null,
  configuredCaps: Record<string, number>,
  powerMode: PowerLimitMode,
): SupplyHeadroomRow[] {
  if (!schedule || !schedule.sessions || schedule.sessions.length === 0) {
    return [];
  }

  const supplySet = new Set<string>(discoveredSupplies.map((s) => s.supplyId));
  const controllersBySupply = new Map<string, Set<string>>();
  for (const sup of discoveredSupplies) {
    controllersBySupply.set(sup.supplyId, new Set(sup.controllers));
  }

  for (const s of schedule.sessions) {
    s.power_domains.forEach((d, idx) => {
      if (!d) return;
      supplySet.add(d);
      const ctrl = s.controller_ids[idx];
      if (ctrl) {
        const set = controllersBySupply.get(d) ?? new Set<string>();
        set.add(ctrl);
        controllersBySupply.set(d, set);
      }
    });
  }
  for (const d of Object.keys(configuredCaps)) supplySet.add(d);
  for (const d of Object.keys(schedule.supply_power_headroom_mw ?? {})) supplySet.add(d);
  for (const d of Object.keys(schedule.supply_peak_active_power_mw ?? {})) supplySet.add(d);

  const infoById = new Map(discoveredSupplies.map((s) => [s.supplyId, s]));
  const peakActiveFromSessions = new Map<string, number>();

  for (const s of schedule.sessions) {
    const sessionActive = new Map<string, number>();
    if (s.domain_power_mw && Object.keys(s.domain_power_mw).length > 0) {
      for (const [d, pwr] of Object.entries(s.domain_power_mw)) {
        sessionActive.set(d, pwr);
      }
    } else {
      s.power_domains.forEach((d, idx) => {
        const memPwr = s.memory_powers_mw?.[idx] ?? 0;
        sessionActive.set(d, (sessionActive.get(d) ?? 0) + memPwr);
      });
    }
    for (const [d, pwr] of sessionActive.entries()) {
      peakActiveFromSessions.set(d, Math.max(peakActiveFromSessions.get(d) ?? 0, pwr));
    }
  }

  const backendHeadroom = schedule.supply_power_headroom_mw ?? {};
  const backendPeakActive = schedule.supply_peak_active_power_mw ?? {};
  const backendPeakTotal = schedule.supply_peak_total_power_mw ?? {};

  return [...supplySet]
    .sort((a, b) => a.localeCompare(b))
    .map((supplyId) => {
      const info = infoById.get(supplyId);
      const configuredLimitMw =
        configuredCaps[supplyId] !== undefined ? configuredCaps[supplyId] : null;
      const rawActive = backendPeakActive[supplyId] ?? peakActiveFromSessions.get(supplyId) ?? 0;
      const scheduledPeakActiveMw = Number(rawActive.toFixed(3));
      const remainingHeadroomMw =
        configuredLimitMw !== null && backendHeadroom[supplyId] !== undefined
          ? backendHeadroom[supplyId]
          : null;
      let scheduledPeakTotalMw: number | null = null;
      if (backendPeakTotal[supplyId] !== undefined) {
        scheduledPeakTotalMw = Number(backendPeakTotal[supplyId].toFixed(3));
      } else if (powerMode === "total" && configuredLimitMw !== null && remainingHeadroomMw !== null) {
        scheduledPeakTotalMw = Number((configuredLimitMw - remainingHeadroomMw).toFixed(3));
      }

      return {
        supplyId,
        controllers: [...(controllersBySupply.get(supplyId) ?? [])].sort(),
        memoryCount: info?.memoryCount ?? 0,
        configuredLimitMw,
        scheduledPeakActiveMw,
        scheduledPeakTotalMw,
        remainingHeadroomMw,
        powerMode,
      };
    });
}
