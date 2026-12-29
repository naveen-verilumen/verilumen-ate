/**
 * API service client for PMIC-7A power-aware scheduling endpoints.
 */

import { getJson, sendJson } from "./api";
import type {
  PMICAlgorithmInfo,
  PMICComparisonResponse,
  PMICRecommendResponse,
  PMICScenarioConfigResponse,
  PMICScheduleResponse,
  PowerLimitMode,
} from "../types/pmicScheduling";

export async function fetchPMICScenarios(): Promise<PMICScenarioConfigResponse[]> {
  return getJson<PMICScenarioConfigResponse[]>("/api/scheduling/pmic/scenarios");
}

export async function fetchPMICAlgorithms(): Promise<PMICAlgorithmInfo[]> {
  return getJson<PMICAlgorithmInfo[]>("/api/scheduling/pmic/algorithms");
}

export async function optimizePMICSchedule(
  scenarioId: string,
  algorithm: string,
  timeoutS = 10.0,
): Promise<PMICScheduleResponse> {
  return sendJson<PMICScheduleResponse>("/api/scheduling/pmic/optimize", "POST", {
    scenario_id: scenarioId,
    algorithm,
    timeout_s: timeoutS,
  });
}

export async function optimizePMICCustomSchedule(
  powerLimitMw: number | null,
  algorithm: string,
  timeoutS = 10.0,
  powerLimitMode: PowerLimitMode = "active",
  supplyPowerCapsMw?: Record<string, number> | null,
): Promise<PMICScheduleResponse> {
  const payload: Record<string, unknown> = {
    power_limit_mode: powerLimitMode,
    algorithm,
    timeout_s: timeoutS,
  };
  if (powerLimitMw !== null) {
    payload.power_limit_mw = powerLimitMw;
  }
  if (supplyPowerCapsMw && Object.keys(supplyPowerCapsMw).length > 0) {
    payload.supply_power_caps_mw = supplyPowerCapsMw;
  }
  return sendJson<PMICScheduleResponse>("/api/scheduling/pmic/optimize", "POST", payload);
}

export async function fetchPMICComparison(scenarioId: string): Promise<PMICComparisonResponse> {
  return getJson<PMICComparisonResponse>(
    `/api/scheduling/pmic/comparison?scenario_id=${encodeURIComponent(scenarioId)}`,
  );
}

export async function recommendPMICSchedule(
  powerLimitMw: number | null,
  powerLimitMode: PowerLimitMode = "active",
  supplyPowerCapsMw?: Record<string, number> | null,
): Promise<PMICRecommendResponse> {
  const payload: Record<string, unknown> = {
    power_limit_mode: powerLimitMode,
  };
  if (powerLimitMw !== null) {
    payload.power_limit_mw = powerLimitMw;
  }
  if (supplyPowerCapsMw && Object.keys(supplyPowerCapsMw).length > 0) {
    payload.supply_power_caps_mw = supplyPowerCapsMw;
  }
  return sendJson<PMICRecommendResponse>("/api/scheduling/pmic/recommend", "POST", payload);
}

