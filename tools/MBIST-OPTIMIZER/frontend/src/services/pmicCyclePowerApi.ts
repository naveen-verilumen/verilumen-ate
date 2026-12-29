/**
 * Isolated API client for Phase 5/6 Opt-In Cycle-Level Power Analysis.
 */

import { sendJson } from "./api";
import type {
  CyclePowerAnalysisRequest,
  CyclePowerAnalysisResponse,
} from "../types/pmicCyclePower";

export async function analyzePMICCyclePower(
  request: CyclePowerAnalysisRequest,
): Promise<CyclePowerAnalysisResponse> {
  return sendJson<CyclePowerAnalysisResponse>(
    "/api/scheduling/pmic/cycle-power/analyze",
    "POST",
    request,
  );
}
