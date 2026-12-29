import type { AgentEmbedKey } from "./agentEmbedUrls";

import demoBlocks from "../../../../packages/verilumen_copilot/tto_demo.json";

export interface SubTestLotResult {
  name: string;
  tested: number;
  pass: number;
  fail: number;
  expected: number;
  limit: number;
  result: "Pass" | "Fail";
}

export interface SubTestConfigItem {
  subId: string;
  name: string;
  conditions: string;
  timeMs: number;
  afterMs: number | string;
  fails12M: number;
  onlyHere: number;
  status: "Keep" | "Candidate" | "Optimized";
}

export interface TimeBreakdown {
  setupMs: number;
  setupPct: number;
  settleMs: number;
  settlePct: number;
  measureMs: number;
  measurePct: number;
  transferMs: number;
  transferPct: number;
  computeMs: number;
  computePct: number;
}

export interface TestBlockDefinition {
  id: string;
  label: string;
  flowCode: string; // e.g. "B01" to "B12"
  flowOrder: number; // 1 to 12
  instrumentHeader: string; // e.g. "PPMU, 64-pin IO parallel"
  baselineMs: number;
  /** Nominal saving in the demo scenario. */
  nominalSavedMs: number;
  correlatedAgents: Array<{
    id: AgentEmbedKey;
    name: string;
    parameter: string;
  }>;
  primaryParameter: string;
  parameterDefinition: string;
  canPrune: boolean;
  isHardwareReference: boolean;
  /** Candidate action tag matching screenshot: Keep, Candidate, Optimized */
  candidateAction: "Keep" | "Candidate" | "Optimized";
  /** Lot-level Pass/Fail status for Lot P72439 */
  status: "pass" | "fail" | "not_run";
  lotTested: number;
  lotPass: number;
  lotFail: number;
  lotFailRate: string;
  lotExpectedFail: number;
  lotFailLimit: number;
  /** Population failure detection across 1.2M historical units */
  failsCaught12M: number;
  failsCaughtPct: string;
  caughtOnlyHere: number;
  caughtOnlyHerePct: string;
  /** Sub-test results on Lot P72439 */
  subTestsLot: SubTestLotResult[];
  /** Fails by tester site (Sites 1 through 8) */
  failsBySite: number[];
  /** Chronological position in test execution flow */
  flowPosition: {
    startMs: number;
    endMs: number;
    runsAfter: string;
    runsBefore: string;
  };
  /** Where the time goes in the test block */
  timeBreakdown: TimeBreakdown;
  /** Optimizer sub-test parameter configurations */
  subTestsConfig: SubTestConfigItem[];
  /** Optimizer recommendation details */
  optimizerRecommendation: {
    title: string;
    timeDelta: string;
    riskDelta: string;
    description: string;
  };
  /** Hardware instrument setup details */
  setupDetails: {
    instrument: string;
    limits: string;
    onFail: string;
    parallelSites: number;
  };
  /** Throughput & cost impact */
  throughputImpact: {
    annualTesterHours: string;
    selectionSaving: string;
    measureRatio: string;
  };
}

// The Copilot reads this same scenario. Do not use demo timings as measured runs.
export const TEST_BLOCKS = demoBlocks as TestBlockDefinition[];
export const FLOW_ORDER_BLOCKS = [...TEST_BLOCKS].sort((a,b) => a.flowOrder - b.flowOrder);
export const NET_MS = TEST_BLOCKS.reduce((sum,b) => sum + b.baselineMs - b.nominalSavedMs, 0);
