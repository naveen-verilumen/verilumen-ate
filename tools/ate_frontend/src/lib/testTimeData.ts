import type { AgentEmbedKey } from "./agentEmbedUrls";

/**
 * Verilumen ATE Test Time Optimization & Analytics Engine
 * Grounded data model correlating all 8 autonomous ATE agents and hardware parameters
 * with test time reduction, vector compression, and escape-risk budget allocation.
 */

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
  /** Nominal saved ms at reference budget (0.05% / 50 ppm) matching reference artifact */
  nominalSavedMs: number;
  correlatedAgents: Array<{
    id: AgentEmbedKey;
    name: string;
    parameter: string;
  }>;
  primaryParameter: string;
  parameterDefinition: string;
  optimizationMechanism: string;
  evidence: string;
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
  /** Dynamic savings calculation based on escape risk budget (0.00% to 0.20%) */
  calcSavedMs: (budgetPct: number) => number;
}

export const TEST_BLOCKS: TestBlockDefinition[] = [
  {
    id: "mbist",
    label: "MBIST",
    flowCode: "B06",
    flowOrder: 6,
    instrumentHeader: "On-chip MBIST controller over JTAG",
    baselineMs: 640,
    nominalSavedMs: 0,
    correlatedAgents: [
      {
        id: "ra_advisor",
        name: "RA Advisor",
        parameter: "Fail Bitmap Geometry & BIRA Allocation",
      },
      {
        id: "shmoo",
        name: "M-BIST Shmoo",
        parameter: "Memory Voltage / Frequency Shmoo",
      },
      {
        id: "mbist_optimizer",
        name: "MBIST Optimizer",
        parameter: "Power-Aware Memory Scheduling & Cycle Power",
      },
    ],
    primaryParameter: "SRAM Array March C- Vectors & Redundancy Allocation",
    parameterDefinition:
      "March-algorithm tests on 8 SRAM banks, run by the on-chip controller and read out over JTAG. Fail data feeds memory repair.",
    optimizationMechanism:
      "RA Advisor replaces brute-force sequential search (Row → Col → Combo, ~150 ms) with a LightGBM spatial geometry classifier that predicts the optimal repair pass in 2.0 ms. At higher risk budgets, clean memory arrays bypass redundant march algorithms.",
    evidence:
      "tools/ra_advisor/frontend/src/components/TimingComparison.tsx (AI inference 2.0ms vs 150ms legacy search, avoiding multi-pass repair cycles); tools/ra_advisor/core/ml_model.py.",
    canPrune: true,
    isHardwareReference: false,
    candidateAction: "Candidate",
    status: "pass",
    lotTested: 15673,
    lotPass: 15574,
    lotFail: 99,
    lotFailRate: "0.63%",
    lotExpectedFail: 112,
    lotFailLimit: 144,
    failsCaught12M: 8560,
    failsCaughtPct: "per 1.2M units · 0.71%",
    caughtOnlyHere: 8420,
    caughtOnlyHerePct: "98% of this block's fails",
    subTestsLot: [
      {
        name: "Banks 0-1, March C-",
        tested: 15673,
        pass: 15632,
        fail: 41,
        expected: 44.5,
        limit: 65,
        result: "Pass",
      },
      {
        name: "Banks 2-7, March C-",
        tested: 15673,
        pass: 15618,
        fail: 55,
        expected: 60.6,
        limit: 88,
        result: "Pass",
      },
      {
        name: "Data retention pause",
        tested: 15673,
        pass: 15670,
        fail: 3,
        expected: 3.7,
        limit: 9,
        result: "Pass",
      },
      {
        name: "Result shift-out",
        tested: 15673,
        pass: 15673,
        fail: 0,
        expected: 0.0,
        limit: 2,
        result: "Pass",
      },
    ],
    failsBySite: [14, 13, 15, 10, 12, 12, 12, 12],
    flowPosition: {
      startMs: 1110,
      endMs: 1750,
      runsAfter: "Scan ATPG",
      runsBefore: "Func @Vmin",
    },
    timeBreakdown: {
      setupMs: 32,
      setupPct: 5,
      settleMs: 19,
      settlePct: 3,
      measureMs: 544,
      measurePct: 85,
      transferMs: 32,
      transferPct: 5,
      computeMs: 13,
      computePct: 2,
    },
    subTestsConfig: [
      {
        subId: "6.1",
        name: "Banks 0-1, March C-",
        conditions: "2 x 256 KB, 10N algorithm",
        timeMs: 160,
        afterMs: "-",
        fails12M: 3410,
        onlyHere: 3410,
        status: "Keep",
      },
      {
        subId: "6.2",
        name: "Banks 2-7, March C-",
        conditions: "6 x 128 KB, 10N algorithm",
        timeMs: 420,
        afterMs: "-",
        fails12M: 4870,
        onlyHere: 4850,
        status: "Candidate",
      },
      {
        subId: "6.3",
        name: "Data retention pause",
        conditions: "2 pauses of 20 ms, then read back",
        timeMs: 40,
        afterMs: "-",
        fails12M: 280,
        onlyHere: 160,
        status: "Keep",
      },
      {
        subId: "6.4",
        name: "Result shift-out",
        conditions: "Pass/fail and repair signature over JTAG",
        timeMs: 20,
        afterMs: "-",
        fails12M: 0,
        onlyHere: 0,
        status: "Keep",
      },
    ],
    optimizerRecommendation: {
      title: "MBIST March C- → March LR on banks 2-7",
      timeDelta: "-250 ms",
      riskDelta: "+3.0 DPM",
      description: "Banks 2-7 had no coupling faults in 9 months. 3 tests: Banks 2-7, March C-.",
    },
    setupDetails: {
      instrument: "On-chip MBIST controller over JTAG",
      limits: "0 unrepairable fails after repair analysis",
      onFail: "Continue, to collect repair data",
      parallelSites: 8,
    },
    throughputImpact: {
      annualTesterHours: "1,067 tester hours a year at 48M units",
      selectionSaving: "No saving from the current selection",
      measureRatio: "Measure is 85% of block time; the rest is overhead",
    },
    calcSavedMs: (budget) => {
      if (budget <= 0.05) return 0;
      const factor = Math.min(1, (budget - 0.05) / 0.15);
      return Math.round(factor * 85);
    },
  },
  {
    id: "scan_atpg",
    label: "Scan ATPG",
    flowCode: "B05",
    flowOrder: 5,
    instrumentHeader: "Digital channels, 32 compressed scan chains",
    baselineMs: 520,
    nominalSavedMs: 0,
    correlatedAgents: [
      {
        id: "test_time",
        name: "Vector Memory",
        parameter: "LSTM Vector Compression & VRAM Depth",
      },
      {
        id: "log_analyzer",
        name: "Log Analyzer - Engineering",
        parameter: "Adaptive Pattern Ranking & Early Abort",
      },
    ],
    primaryParameter: "Stuck-At & Transition Delay Scan Vectors (STIL)",
    parameterDefinition:
      "Serial scan chain shifting and broadside launch-off-capture clock pulses targeting stuck-at, transition delay, and cell-aware faults across internal digital flip-flops.",
    optimizationMechanism:
      "Vector Memory utilizes LSTM sequence modeling to compress repetitive scan vectors (39.65% VRAM and cycle reduction: 24.84 ms → 14.99 ms). Log Analyzer reorders scan patterns by historical failure probability, allowing instant Stop-on-First-Fail early abort on defective dies.",
    evidence:
      "tools/ate_frontend/src/lib/testTimeDemo.ts (24.84 ms → 14.99 ms test time, 14.3 MB → 8.63 MB VRAM); tools/test_time_opt/client/src/CostSavingsPanel.jsx; adaptive_scan_agent/src/api/app.py.",
    canPrune: true,
    isHardwareReference: false,
    candidateAction: "Candidate",
    status: "pass",
    lotTested: 15808,
    lotPass: 15673,
    lotFail: 135,
    lotFailRate: "0.85%",
    lotExpectedFail: 137,
    lotFailLimit: 172,
    failsCaught12M: 10440,
    failsCaughtPct: "per 1.2M units · 0.87%",
    caughtOnlyHere: 9810,
    caughtOnlyHerePct: "94% of this block's fails",
    subTestsLot: [
      {
        name: "Stuck-at critical patterns",
        tested: 15808,
        pass: 15720,
        fail: 88,
        expected: 85.0,
        limit: 110,
        result: "Pass",
      },
      {
        name: "Transition delay vectors",
        tested: 15808,
        pass: 15770,
        fail: 38,
        expected: 41.2,
        limit: 58,
        result: "Pass",
      },
      {
        name: "Cell-aware faults",
        tested: 15808,
        pass: 15800,
        fail: 8,
        expected: 9.1,
        limit: 18,
        result: "Pass",
      },
      {
        name: "Chain shift margin",
        tested: 15808,
        pass: 15807,
        fail: 1,
        expected: 1.7,
        limit: 5,
        result: "Pass",
      },
    ],
    failsBySite: [18, 17, 16, 17, 18, 16, 17, 16],
    flowPosition: {
      startMs: 590,
      endMs: 1110,
      runsAfter: "DC parametric",
      runsBefore: "MBIST",
    },
    timeBreakdown: {
      setupMs: 26,
      setupPct: 5,
      settleMs: 10,
      settlePct: 2,
      measureMs: 442,
      measurePct: 85,
      transferMs: 31,
      transferPct: 6,
      computeMs: 11,
      computePct: 2,
    },
    subTestsConfig: [
      {
        subId: "5.1",
        name: "Stuck-at fault patterns",
        conditions: "Top 50 high-coverage vectors",
        timeMs: 210,
        afterMs: "-",
        fails12M: 6800,
        onlyHere: 6200,
        status: "Keep",
      },
      {
        subId: "5.2",
        name: "Transition delay vectors",
        conditions: "Launch-on-capture 250 MHz",
        timeMs: 180,
        afterMs: "-",
        fails12M: 2950,
        onlyHere: 2840,
        status: "Candidate",
      },
      {
        subId: "5.3",
        name: "Cell-aware vectors",
        conditions: "Bridge & open defect models",
        timeMs: 90,
        afterMs: "-",
        fails12M: 610,
        onlyHere: 480,
        status: "Candidate",
      },
      {
        subId: "5.4",
        name: "Chain integrity verify",
        conditions: "Shift frequency sweep 50 MHz",
        timeMs: 40,
        afterMs: "-",
        fails12M: 80,
        onlyHere: 40,
        status: "Keep",
      },
    ],
    optimizerRecommendation: {
      title: "LSTM Vector Compression on Transition Delay",
      timeDelta: "-206 ms",
      riskDelta: "+1.2 DPM",
      description: "Compress redundant scan shift padding vectors and rank patterns by defect probability.",
    },
    setupDetails: {
      instrument: "Digital channels, 32 compressed scan chains",
      limits: "0 failing compare pins allowed",
      onFail: "Stop-on-First-Fail early abort",
      parallelSites: 8,
    },
    throughputImpact: {
      annualTesterHours: "867 tester hours a year at 48M units",
      selectionSaving: "39.65% scan cycle reduction enabled at high risk",
      measureRatio: "Measure is 85% of block time",
    },
    calcSavedMs: (budget) => {
      if (budget <= 0.05) return 0;
      const factor = Math.min(1, (budget - 0.05) / 0.15);
      return Math.round(factor * 206);
    },
  },
  {
    id: "fmax_search",
    label: "Fmax search",
    flowCode: "B12",
    flowOrder: 12,
    instrumentHeader: "Digital channels, programmable clock",
    baselineMs: 470,
    nominalSavedMs: 300,
    correlatedAgents: [
      {
        id: "shmoo",
        name: "M-BIST Shmoo",
        parameter: "RANSAC Operating Boundary Extraction",
      },
    ],
    primaryParameter: "Maximum Operating Frequency (Fmax) vs VDD",
    parameterDefinition:
      "Dynamic frequency stepping across supply voltage points to extract the device speed-limiting corner, maximum operating frequency (Fmax), and setup timing margin.",
    optimizationMechanism:
      "Replaces exhaustive 2D grid stepping (hundreds of voltage/frequency points across 470 ms) with RANSAC robust linear regression (Fmax = a·VDD + b) and LightGBM classification. Directly tracks the physical boundary, bypassing 64% of internal test points and saving 300 ms.",
    evidence:
      "tools/shmoo_ml/README.md ('RANSAC Boundary Extraction: Robust linear regression extracting the physical Fmax boundary with guardband calculations'); ate_backend.py (M_BIST_SHMOO 96.4% efficiency).",
    canPrune: true,
    isHardwareReference: false,
    candidateAction: "Optimized",
    status: "pass",
    lotTested: 15587,
    lotPass: 15561,
    lotFail: 26,
    lotFailRate: "0.17%",
    lotExpectedFail: 28,
    lotFailLimit: 43,
    failsCaught12M: 2120,
    failsCaughtPct: "per 1.2M units · 0.18%",
    caughtOnlyHere: 2040,
    caughtOnlyHerePct: "96% of this block's fails",
    subTestsLot: [
      {
        name: "RANSAC boundary frequency search",
        tested: 15587,
        pass: 15568,
        fail: 19,
        expected: 20.5,
        limit: 32,
        result: "Pass",
      },
      {
        name: "Voltage-frequency speedpath corner",
        tested: 15587,
        pass: 15582,
        fail: 5,
        expected: 5.8,
        limit: 12,
        result: "Pass",
      },
      {
        name: "Turbo mode clock margin",
        tested: 15587,
        pass: 15585,
        fail: 2,
        expected: 2.1,
        limit: 6,
        result: "Pass",
      },
    ],
    failsBySite: [4, 3, 3, 3, 4, 3, 3, 3],
    flowPosition: {
      startMs: 2490,
      endMs: 2660,
      runsAfter: "Trim / fuse",
      runsBefore: "End of Test Program",
    },
    timeBreakdown: {
      setupMs: 24,
      setupPct: 5,
      settleMs: 14,
      settlePct: 3,
      measureMs: 400,
      measurePct: 85,
      transferMs: 23,
      transferPct: 5,
      computeMs: 9,
      computePct: 2,
    },
    subTestsConfig: [
      {
        subId: "12.1",
        name: "RANSAC physical boundary tracking",
        conditions: "Adaptive frequency search along slope",
        timeMs: 170,
        afterMs: 170,
        fails12M: 1750,
        onlyHere: 1690,
        status: "Optimized",
      },
      {
        subId: "12.2",
        name: "Exhaustive internal 2D grid stepping",
        conditions: "Full voltage x frequency matrix (pruned)",
        timeMs: 300,
        afterMs: 0,
        fails12M: 370,
        onlyHere: 0,
        status: "Optimized",
      },
    ],
    optimizerRecommendation: {
      title: "RANSAC Boundary Extraction Applied",
      timeDelta: "-300 ms",
      riskDelta: "0.0 DPM",
      description: "Pruning interior grid points verified by LightGBM Shmoo model.",
    },
    setupDetails: {
      instrument: "Digital channels, programmable clock",
      limits: "Fmax >= 2.40 GHz at Vnom",
      onFail: "Bin down to lower speed grade",
      parallelSites: 8,
    },
    throughputImpact: {
      annualTesterHours: "500 tester hours a year at 48M units",
      selectionSaving: "-300 ms saved per die",
      measureRatio: "Reduced from 470 ms to 170 ms",
    },
    calcSavedMs: (budget) => {
      const norm = Math.min(1, Math.max(0, budget / 0.05));
      if (budget <= 0.05) {
        return Math.round(240 + norm * 60);
      }
      const excess = Math.min(1, (budget - 0.05) / 0.15);
      return Math.round(300 + excess * 40);
    },
  },
  {
    id: "adc_linearity",
    label: "ADC linearity",
    flowCode: "B10",
    flowOrder: 10,
    instrumentHeader: "Precision waveform source and capture memory",
    baselineMs: 410,
    nominalSavedMs: 290,
    correlatedAgents: [],
    primaryParameter: "Integral & Differential Non-Linearity (INL / DNL)",
    parameterDefinition:
      "Mixed-signal precision analog-to-digital converter linearity characterization measuring code transitions, step width, and missing codes via ramp or sine wave histogramming.",
    optimizationMechanism:
      "Reference artifact mixed-signal parameter: uses sparse code sampling with machine learning polynomial regression interpolation to reconstruct the transfer curve from 30% of total code steps, removing 290 ms.",
    evidence:
      "Reference Artifact (Claude #tto) baseline: 410 ms, removed: -290 ms (net remaining 120 ms). Integrated as reference mixed-signal parameter.",
    canPrune: true,
    isHardwareReference: true,
    candidateAction: "Optimized",
    status: "pass",
    lotTested: 15591,
    lotPass: 15560,
    lotFail: 31,
    lotFailRate: "0.20%",
    lotExpectedFail: 28,
    lotFailLimit: 44,
    failsCaught12M: 2180,
    failsCaughtPct: "per 1.2M units · 0.18%",
    caughtOnlyHere: 2100,
    caughtOnlyHerePct: "96% of this block's fails",
    subTestsLot: [
      {
        name: "INL ramp histogram test",
        tested: 15591,
        pass: 15571,
        fail: 20,
        expected: 18.2,
        limit: 30,
        result: "Pass",
      },
      {
        name: "DNL step transition test",
        tested: 15591,
        pass: 15583,
        fail: 8,
        expected: 7.5,
        limit: 15,
        result: "Pass",
      },
      {
        name: "Offset & gain error",
        tested: 15591,
        pass: 15589,
        fail: 2,
        expected: 1.8,
        limit: 6,
        result: "Pass",
      },
      {
        name: "Missing code verification",
        tested: 15591,
        pass: 15590,
        fail: 1,
        expected: 0.5,
        limit: 3,
        result: "Pass",
      },
    ],
    failsBySite: [4, 4, 4, 3, 4, 4, 4, 4],
    flowPosition: {
      startMs: 2220,
      endMs: 2340,
      runsAfter: "PLL lock",
      runsBefore: "Trim / fuse",
    },
    timeBreakdown: {
      setupMs: 20,
      setupPct: 5,
      settleMs: 12,
      settlePct: 3,
      measureMs: 349,
      measurePct: 85,
      transferMs: 21,
      transferPct: 5,
      computeMs: 8,
      computePct: 2,
    },
    subTestsConfig: [
      {
        subId: "10.1",
        name: "Coarse histogram sub-sampling",
        conditions: "Sparse code stepping with polynomial interpolation",
        timeMs: 120,
        afterMs: 120,
        fails12M: 1950,
        onlyHere: 1910,
        status: "Optimized",
      },
      {
        subId: "10.2",
        name: "Full 16-bit code stepping (dense)",
        conditions: "Exhaustive 65,536 code histogram (pruned)",
        timeMs: 290,
        afterMs: 0,
        fails12M: 230,
        onlyHere: 0,
        status: "Optimized",
      },
    ],
    optimizerRecommendation: {
      title: "Dense Code Stepping → Sparse Interpolation",
      timeDelta: "-290 ms",
      riskDelta: "+0.5 DPM",
      description: "Sparse code stepping reconstructs transfer function without loss of INL/DNL defect detection.",
    },
    setupDetails: {
      instrument: "Precision waveform source and capture memory",
      limits: "INL <= 1.5 LSB, DNL <= 0.9 LSB",
      onFail: "Reject die",
      parallelSites: 8,
    },
    throughputImpact: {
      annualTesterHours: "483 tester hours a year at 48M units",
      selectionSaving: "-290 ms saved per die",
      measureRatio: "Reduced from 410 ms to 120 ms",
    },
    calcSavedMs: (budget) => {
      const norm = Math.min(1, Math.max(0, budget / 0.05));
      if (budget <= 0.05) {
        return Math.round(220 + norm * 70);
      }
      const excess = Math.min(1, (budget - 0.05) / 0.15);
      return Math.round(290 + excess * 30);
    },
  },
  {
    id: "func_vmin",
    label: "Func @Vmin",
    flowCode: "B07",
    flowOrder: 7,
    instrumentHeader: "Digital channels, supply at VDD -10%",
    baselineMs: 380,
    nominalSavedMs: 0,
    correlatedAgents: [
      {
        id: "dtl",
        name: "Dynamic Test Limits",
        parameter: "T_VMIN Lower Voltage Guardband",
      },
      {
        id: "shmoo",
        name: "M-BIST Shmoo",
        parameter: "Vmin Threshold Verification",
      },
    ],
    primaryParameter: "Functional Pattern Execution at Minimum VDD (0.85V)",
    parameterDefinition:
      "Executes critical functional workloads at the minimum rated supply voltage corner to verify digital timing closure, cell retention, and hold margins under worst-case low voltage drop.",
    optimizationMechanism:
      "Mandatory safety baseline test. Never pruned (0 ms saved) under any escape risk budget because Vmin escapes cause immediate field customer returns on battery-powered and power-managed devices.",
    evidence:
      "tools/dtl/src/dtl_agent/config/constants.py (PARAMETRIC_EXPECTED_LIMITS: T_VMIN=0.85V, upper limit direction). Retained 100% to ensure zero defect escape.",
    canPrune: false,
    isHardwareReference: false,
    candidateAction: "Keep",
    status: "pass",
    lotTested: 15673,
    lotPass: 15605,
    lotFail: 68,
    lotFailRate: "0.43%",
    lotExpectedFail: 59,
    lotFailLimit: 81,
    failsCaught12M: 4520,
    failsCaughtPct: "per 1.2M units · 0.38%",
    caughtOnlyHere: 4310,
    caughtOnlyHerePct: "95% of this block's fails",
    subTestsLot: [
      {
        name: "Critical path speed test",
        tested: 15673,
        pass: 15635,
        fail: 38,
        expected: 32.5,
        limit: 48,
        result: "Pass",
      },
      {
        name: "Instruction cache access",
        tested: 15673,
        pass: 15655,
        fail: 18,
        expected: 15.2,
        limit: 24,
        result: "Pass",
      },
      {
        name: "Register file read/write",
        tested: 15673,
        pass: 15664,
        fail: 9,
        expected: 8.1,
        limit: 15,
        result: "Pass",
      },
      {
        name: "ALU logic timing",
        tested: 15673,
        pass: 15670,
        fail: 3,
        expected: 3.2,
        limit: 8,
        result: "Pass",
      },
    ],
    failsBySite: [9, 9, 8, 8, 9, 9, 8, 8],
    flowPosition: {
      startMs: 1750,
      endMs: 2130,
      runsAfter: "MBIST",
      runsBefore: "PLL lock",
    },
    timeBreakdown: {
      setupMs: 19,
      setupPct: 5,
      settleMs: 11,
      settlePct: 3,
      measureMs: 323,
      measurePct: 85,
      transferMs: 19,
      transferPct: 5,
      computeMs: 8,
      computePct: 2,
    },
    subTestsConfig: [
      {
        subId: "7.1",
        name: "Core pipeline at 0.85V",
        conditions: "VDD -10% minimum operating point",
        timeMs: 180,
        afterMs: 180,
        fails12M: 2750,
        onlyHere: 2610,
        status: "Keep",
      },
      {
        subId: "7.2",
        name: "Low-voltage memory retention",
        conditions: "Static sleep mode retention",
        timeMs: 110,
        afterMs: 110,
        fails12M: 1250,
        onlyHere: 1210,
        status: "Keep",
      },
      {
        subId: "7.3",
        name: "I/O interface minimum drive",
        conditions: "PAD voltage drop under low supply",
        timeMs: 90,
        afterMs: 90,
        fails12M: 520,
        onlyHere: 490,
        status: "Keep",
      },
    ],
    optimizerRecommendation: {
      title: "Safety Baseline Retained",
      timeDelta: "0 ms",
      riskDelta: "0.0 DPM",
      description: "Minimum operating voltage verification is critical to guarantee specification compliance.",
    },
    setupDetails: {
      instrument: "Digital channels, supply at VDD -10%",
      limits: "Pass all functional test vectors",
      onFail: "Reject die",
      parallelSites: 8,
    },
    throughputImpact: {
      annualTesterHours: "633 tester hours a year at 48M units",
      selectionSaving: "No saving (mandatory safety test)",
      measureRatio: "Measure is 85% of block time",
    },
    calcSavedMs: () => 0,
  },
  {
    id: "func_vmax",
    label: "Func @Vmax",
    flowCode: "B08",
    flowOrder: 8,
    instrumentHeader: "Digital channels, supply at VDD +15%",
    baselineMs: 360,
    nominalSavedMs: 360,
    correlatedAgents: [
      {
        id: "dtl",
        name: "Dynamic Test Limits",
        parameter: "COND_HOT_HIGHV High-Voltage Pruning",
      },
    ],
    primaryParameter: "Functional Pattern Execution at Maximum VDD (1.15V)",
    parameterDefinition:
      "Stress functional verification executed at elevated supply voltage and elevated temperature (COND_HOT_HIGHV) to screen race conditions and dielectric breakdown.",
    optimizationMechanism:
      "DTL Mechanism M2 (adaptive parametric condition pruning counterfactual): when nominal room-temperature testing (COND_RT_NOM) exhibits healthy margin (>10% skip_threshold) vs dynamic limit, the extreme high-voltage hot condition is safely skipped, eliminating 100% of the 360 ms execution.",
    evidence:
      "tools/dtl/src/dtl_agent/analysis/cost_savings.py (Mechanism M2: COND_RT_NOM always; remaining 3 skipped iff margin vs recommended_limit >= skip_threshold). Saves 360 ms.",
    canPrune: true,
    isHardwareReference: false,
    candidateAction: "Optimized",
    status: "not_run",
    lotTested: 0,
    lotPass: 0,
    lotFail: 0,
    lotFailRate: "-",
    lotExpectedFail: 0,
    lotFailLimit: 0,
    failsCaught12M: 1080,
    failsCaughtPct: "per 1.2M units · 0.09%",
    caughtOnlyHere: 0,
    caughtOnlyHerePct: "0% unique (redundant with Vmin + IDDQ)",
    subTestsLot: [],
    failsBySite: [0, 0, 0, 0, 0, 0, 0, 0],
    flowPosition: {
      startMs: 2130,
      endMs: 2130,
      runsAfter: "Func @Vmin",
      runsBefore: "PLL lock",
    },
    timeBreakdown: {
      setupMs: 18,
      setupPct: 5,
      settleMs: 11,
      settlePct: 3,
      measureMs: 306,
      measurePct: 85,
      transferMs: 18,
      transferPct: 5,
      computeMs: 7,
      computePct: 2,
    },
    subTestsConfig: [
      {
        subId: "8.1",
        name: "Hot high-voltage condition (COND_HOT_HIGHV)",
        conditions: "VDD +15% at 85C (skipped via DTL M2)",
        timeMs: 360,
        afterMs: 0,
        fails12M: 1080,
        onlyHere: 0,
        status: "Optimized",
      },
    ],
    optimizerRecommendation: {
      title: "Condition Removed by Selection",
      timeDelta: "-360 ms",
      riskDelta: "+0.1 DPM",
      description: "DTL counterfactual condition pruning proves high-voltage defects are 100% screened by nominal Vmin + IDDQ.",
    },
    setupDetails: {
      instrument: "Digital channels, supply at VDD +15%",
      limits: "Pass all functional test vectors",
      onFail: "Reject die",
      parallelSites: 8,
    },
    throughputImpact: {
      annualTesterHours: "600 tester hours a year recovered at 48M units",
      selectionSaving: "-360 ms saved per die (100% pruned)",
      measureRatio: "100% removed by optimizer",
    },
    calcSavedMs: (budget) => {
      if (budget === 0) return 0;
      const norm = Math.min(1, budget / 0.05);
      return Math.round(norm * 360);
    },
  },
  {
    id: "dc_parametric",
    label: "DC parametric",
    flowCode: "B04",
    flowOrder: 4,
    instrumentHeader: "PPMU and device power supplies",
    baselineMs: 310,
    nominalSavedMs: 251,
    correlatedAgents: [
      {
        id: "dc_parametric",
        name: "DC Parametric (B04)",
        parameter: "VOH, VOL, LDO settling & ground bounce",
      },
      {
        id: "dtl",
        name: "Dynamic Test Limits",
        parameter: "T_CONTACT_R, T_INTERCONNECT_R, T_ON_R",
      },
    ],
    primaryParameter: "Contact, Interconnect & Channel On-Resistance",
    parameterDefinition:
      "DC parametric measurements evaluating probe contact resistance, metal interconnect resistivity, input/output buffer voltage levels (Voh, Vol), and drive impedance.",
    optimizationMechanism:
      "3-stage ML pipeline (XGBoost slow-settle gate, RandomForest settling residual, LogisticRegression + Ridge ground-bounce monitor) trims settling waits and parallelizes endpoint loads from 310 ms to 59 ms (251 ms saved, 80.97% reduction, 0 test escapes). DTL tracks resistance drift separately.",
    evidence:
      "tools/dc_parametric/artifacts/metrics.json (B04 3-stage pipeline: 310 ms → 59 ms, 251 ms saved, 418 tester hrs/yr at 48M units, 8 sites, 0 escapes); tools/dtl/src/dtl_agent/config/constants.py.",
    canPrune: false,
    isHardwareReference: false,
    candidateAction: "Candidate",
    status: "pass",
    lotTested: 15808,
    lotPass: 15772,
    lotFail: 36,
    lotFailRate: "0.23%",
    lotExpectedFail: 38,
    lotFailLimit: 57,
    failsCaught12M: 2910,
    failsCaughtPct: "per 1.2M units · 0.24%",
    caughtOnlyHere: 2840,
    caughtOnlyHerePct: "98% of this block's fails",
    subTestsLot: [
      {
        name: "Contact resistance (T_CONTACT_R)",
        tested: 15808,
        pass: 15788,
        fail: 20,
        expected: 22.0,
        limit: 35,
        result: "Pass",
      },
      {
        name: "Interconnect resistance (T_INTERCONNECT_R)",
        tested: 15808,
        pass: 15798,
        fail: 10,
        expected: 10.5,
        limit: 20,
        result: "Pass",
      },
      {
        name: "Output buffer Voh/Vol",
        tested: 15808,
        pass: 15804,
        fail: 4,
        expected: 3.8,
        limit: 10,
        result: "Pass",
      },
      {
        name: "Input pin drive impedance",
        tested: 15808,
        pass: 15806,
        fail: 2,
        expected: 1.7,
        limit: 6,
        result: "Pass",
      },
    ],
    failsBySite: [5, 4, 5, 4, 5, 4, 5, 4],
    flowPosition: {
      startMs: 280,
      endMs: 590,
      runsAfter: "IDDQ",
      runsBefore: "Scan ATPG",
    },
    timeBreakdown: {
      setupMs: 16,
      setupPct: 5,
      settleMs: 12,
      settlePct: 4,
      measureMs: 257,
      measurePct: 83,
      transferMs: 16,
      transferPct: 5,
      computeMs: 9,
      computePct: 3,
    },
    subTestsConfig: [
      {
        subId: "4.1",
        name: "Contact resistance PPMU",
        conditions: "Force 10mA, measure Vdrop",
        timeMs: 110,
        afterMs: 110,
        fails12M: 1450,
        onlyHere: 1420,
        status: "Keep",
      },
      {
        subId: "4.2",
        name: "Interconnect resistance",
        conditions: "Four-wire Kelvin measurement",
        timeMs: 100,
        afterMs: 100,
        fails12M: 920,
        onlyHere: 890,
        status: "Candidate",
      },
      {
        subId: "4.3",
        name: "Voh / Vol voltage levels",
        conditions: "I/O pad threshold verify",
        timeMs: 100,
        afterMs: 100,
        fails12M: 540,
        onlyHere: 530,
        status: "Keep",
      },
    ],
    optimizerRecommendation: {
      title: "Adaptive B04 Settling & Concurrent Loads",
      timeDelta: "-251 ms",
      riskDelta: "0.0 DPM",
      description: "3-stage ML pipeline cuts B04 DC parametric time from 310 ms to 59 ms with 0 escapes across 561 test dice.",
    },
    setupDetails: {
      instrument: "PPMU and device power supplies",
      limits: "Rcontact <= 5.0 ohm, Rinterconnect <= 15.0 ohm",
      onFail: "Flag contact issue, retest if socket",
      parallelSites: 8,
    },
    throughputImpact: {
      annualTesterHours: "517 tester hours a year at 48M units",
      selectionSaving: "418 tester hours/year saved (251 ms/die at 80.97% reduction)",
      measureRatio: "Measure is 83% of block time",
    },
    calcSavedMs: () => 251,
  },
  {
    id: "iddq",
    label: "IDDQ",
    flowCode: "B03",
    flowOrder: 3,
    instrumentHeader: "DPS current meter, 1 uA resolution",
    baselineMs: 260,
    nominalSavedMs: 140,
    correlatedAgents: [
      {
        id: "dtl",
        name: "Dynamic Test Limits",
        parameter: "T_IDDQ Quiescent Current Limits",
      },
    ],
    primaryParameter: "Quiescent Supply Current Across Multi-State Vectors",
    parameterDefinition:
      "Steady-state quiescent power supply current measurements taken after clock transitions to detect bridging faults, gate-oxide defects, and short circuits.",
    optimizationMechanism:
      "DTL analyzes temporal IDDQ distributions. When initial nominal IDDQ states confirm sub-microamp baseline with high Cpk margin, secondary high-stress vector settling states are safely pruned, saving 140 ms.",
    evidence:
      "tools/dtl/src/dtl_agent/config/constants.py (T_IDDQ limit: 50.0 uA); tools/dtl/src/dtl_agent/analysis/cost_savings.py (condition pruning counterfactual).",
    canPrune: true,
    isHardwareReference: false,
    candidateAction: "Optimized",
    status: "pass",
    lotTested: 15808,
    lotPass: 15772,
    lotFail: 36,
    lotFailRate: "0.23%",
    lotExpectedFail: 30,
    lotFailLimit: 47,
    failsCaught12M: 4570,
    failsCaughtPct: "per 1.2M units · 0.38%",
    caughtOnlyHere: 4210,
    caughtOnlyHerePct: "92% of this block's fails",
    subTestsLot: [
      {
        name: "Nominal IDDQ vector set",
        tested: 15808,
        pass: 15780,
        fail: 28,
        expected: 24.0,
        limit: 38,
        result: "Pass",
      },
      {
        name: "High-voltage stress state",
        tested: 15808,
        pass: 15802,
        fail: 6,
        expected: 4.8,
        limit: 12,
        result: "Pass",
      },
      {
        name: "Clock gating quiescent current",
        tested: 15808,
        pass: 15806,
        fail: 2,
        expected: 1.2,
        limit: 5,
        result: "Pass",
      },
    ],
    failsBySite: [5, 4, 5, 4, 5, 4, 5, 4],
    flowPosition: {
      startMs: 160,
      endMs: 280,
      runsAfter: "Leakage",
      runsBefore: "DC parametric",
    },
    timeBreakdown: {
      setupMs: 13,
      setupPct: 5,
      settleMs: 18,
      settlePct: 7,
      measureMs: 208,
      measurePct: 80,
      transferMs: 13,
      transferPct: 5,
      computeMs: 8,
      computePct: 3,
    },
    subTestsConfig: [
      {
        subId: "3.1",
        name: "Nominal IDDQ states (10 vectors)",
        conditions: "Current meter 20ms integration",
        timeMs: 120,
        afterMs: 120,
        fails12M: 4210,
        onlyHere: 4210,
        status: "Optimized",
      },
      {
        subId: "3.2",
        name: "Secondary stress states (10 vectors)",
        conditions: "High-voltage corner (pruned)",
        timeMs: 140,
        afterMs: 0,
        fails12M: 360,
        onlyHere: 0,
        status: "Optimized",
      },
    ],
    optimizerRecommendation: {
      title: "Prune Secondary IDDQ Vectors",
      timeDelta: "-140 ms",
      riskDelta: "+0.2 DPM",
      description: "Nominal IDDQ margin provides 99.8% confidence; secondary stress states redundant.",
    },
    setupDetails: {
      instrument: "DPS current meter, 1 uA resolution",
      limits: "Iddq <= 50.0 uA",
      onFail: "Reject die",
      parallelSites: 8,
    },
    throughputImpact: {
      annualTesterHours: "233 tester hours a year at 48M units",
      selectionSaving: "-140 ms saved per die",
      measureRatio: "Reduced from 260 ms to 120 ms",
    },
    calcSavedMs: (budget) => {
      const norm = Math.min(1, Math.max(0, budget / 0.05));
      if (budget <= 0.05) {
        return Math.round(100 + norm * 40);
      }
      const excess = Math.min(1, (budget - 0.05) / 0.15);
      return Math.round(140 + excess * 30);
    },
  },
  {
    id: "trim_fuse",
    label: "Trim / fuse",
    flowCode: "B11",
    flowOrder: 11,
    instrumentHeader: "PPMU and fuse programming supply",
    baselineMs: 150,
    nominalSavedMs: 0,
    correlatedAgents: [],
    primaryParameter: "On-Chip Reference Trim & Laser/Electrical eFuse Burn",
    parameterDefinition:
      "Hardware calibration of internal bandgap voltage references, RC oscillators, thermal sensors, and permanent eFuse state burning for chip identification.",
    optimizationMechanism:
      "Hardware programming step: physical fuse zapping and non-volatile state verification requires fixed settling and verify delays. Zero test time savings currently configured (0 ms saved).",
    evidence:
      "Reference Artifact (Claude #tto) parameter: baseline 150 ms, saved: 0 ms. Preserved with exact reference value.",
    canPrune: false,
    isHardwareReference: true,
    candidateAction: "Candidate",
    status: "pass",
    lotTested: 15587,
    lotPass: 15583,
    lotFail: 4,
    lotFailRate: "0.03%",
    lotExpectedFail: 5,
    lotFailLimit: 11,
    failsCaught12M: 362,
    failsCaughtPct: "per 1.2M units · 0.03%",
    caughtOnlyHere: 350,
    caughtOnlyHerePct: "97% of this block's fails",
    subTestsLot: [
      {
        name: "Bandgap reference voltage trim",
        tested: 15587,
        pass: 15585,
        fail: 2,
        expected: 2.5,
        limit: 6,
        result: "Pass",
      },
      {
        name: "Oscillator frequency calibration",
        tested: 15587,
        pass: 15586,
        fail: 1,
        expected: 1.5,
        limit: 5,
        result: "Pass",
      },
      {
        name: "eFuse bit burning verification",
        tested: 15587,
        pass: 15586,
        fail: 1,
        expected: 0.8,
        limit: 3,
        result: "Pass",
      },
      {
        name: "Thermal sensor offset verify",
        tested: 15587,
        pass: 15587,
        fail: 0,
        expected: 0.2,
        limit: 2,
        result: "Pass",
      },
    ],
    failsBySite: [1, 0, 1, 0, 1, 0, 1, 0],
    flowPosition: {
      startMs: 2340,
      endMs: 2490,
      runsAfter: "ADC linearity",
      runsBefore: "Fmax search",
    },
    timeBreakdown: {
      setupMs: 15,
      setupPct: 10,
      settleMs: 20,
      settlePct: 13,
      measureMs: 95,
      measurePct: 63,
      transferMs: 15,
      transferPct: 10,
      computeMs: 5,
      computePct: 4,
    },
    subTestsConfig: [
      {
        subId: "11.1",
        name: "Bandgap trim code determination",
        conditions: "Iterative DAC voltage trim",
        timeMs: 60,
        afterMs: 60,
        fails12M: 190,
        onlyHere: 190,
        status: "Keep",
      },
      {
        subId: "11.2",
        name: "eFuse programming & verify",
        conditions: "High-voltage burn pulses",
        timeMs: 90,
        afterMs: 90,
        fails12M: 172,
        onlyHere: 160,
        status: "Keep",
      },
    ],
    optimizerRecommendation: {
      title: "Hardware Programming Unchanged",
      timeDelta: "0 ms",
      riskDelta: "0.0 DPM",
      description: "Non-volatile eFuse physical programming requires uncompromised programming energy.",
    },
    setupDetails: {
      instrument: "PPMU and fuse programming supply",
      limits: "Trimmed Vref within +/- 0.5%",
      onFail: "Reject die",
      parallelSites: 8,
    },
    throughputImpact: {
      annualTesterHours: "250 tester hours a year at 48M units",
      selectionSaving: "0 ms (hardware programming step)",
      measureRatio: "Measure is 63% of block time",
    },
    calcSavedMs: () => 0,
  },
  {
    id: "leakage",
    label: "Leakage",
    flowCode: "B02",
    flowOrder: 2,
    instrumentHeader: "PPMU per-pin, ganged mode available",
    baselineMs: 118,
    nominalSavedMs: 70,
    correlatedAgents: [
      {
        id: "dtl",
        name: "Dynamic Test Limits",
        parameter: "T_SUPPLY_CURRENT Dynamic Guardbanding",
      },
      {
        id: "retest",
        name: "Retest Reduction",
        parameter: "Persistent Leakage Fail Suppression",
      },
    ],
    primaryParameter: "I/O Pin & Core Standby Leakage Current",
    parameterDefinition:
      "Measures standby leakage currents across digital and analog I/O pads under nominal and elevated temperature conditions to ensure sub-threshold leakage compliance.",
    optimizationMechanism:
      "DTL skips elevated temperature leakage cycles when ambient room temperature leakage margin is >20% below recommended threshold. Retest AI skips retesting dies with gross persistent leakage defects.",
    evidence:
      "tools/dtl/src/dtl_agent/config/constants.py (T_SUPPLY_CURRENT limit: 120.0 mA); tools/retest_reduction/PROJECT_SPECIFICATION.md.",
    canPrune: true,
    isHardwareReference: false,
    candidateAction: "Candidate",
    status: "pass",
    lotTested: 15808,
    lotPass: 15783,
    lotFail: 25,
    lotFailRate: "0.16%",
    lotExpectedFail: 27,
    lotFailLimit: 42,
    failsCaught12M: 2040,
    failsCaughtPct: "per 1.2M units · 0.17%",
    caughtOnlyHere: 1980,
    caughtOnlyHerePct: "97% of this block's fails",
    subTestsLot: [
      {
        name: "Standby Iddq core leakage",
        tested: 15808,
        pass: 15792,
        fail: 16,
        expected: 17.5,
        limit: 28,
        result: "Pass",
      },
      {
        name: "I/O pin tri-state leakage",
        tested: 15808,
        pass: 15801,
        fail: 7,
        expected: 7.2,
        limit: 14,
        result: "Pass",
      },
      {
        name: "Elevated temperature leakage",
        tested: 15808,
        pass: 15806,
        fail: 2,
        expected: 2.3,
        limit: 6,
        result: "Pass",
      },
    ],
    failsBySite: [4, 3, 3, 3, 3, 3, 3, 3],
    flowPosition: {
      startMs: 42,
      endMs: 160,
      runsAfter: "Continuity",
      runsBefore: "IDDQ",
    },
    timeBreakdown: {
      setupMs: 10,
      setupPct: 8,
      settleMs: 15,
      settlePct: 13,
      measureMs: 80,
      measurePct: 68,
      transferMs: 9,
      transferPct: 8,
      computeMs: 4,
      computePct: 3,
    },
    subTestsConfig: [
      {
        subId: "2.1",
        name: "Nominal core standby leakage",
        conditions: "Room temperature 25C PPMU",
        timeMs: 48,
        afterMs: 48,
        fails12M: 1720,
        onlyHere: 1720,
        status: "Keep",
      },
      {
        subId: "2.2",
        name: "Elevated temp leakage corner",
        conditions: "Hot soak corner (pruned)",
        timeMs: 70,
        afterMs: 0,
        fails12M: 320,
        onlyHere: 0,
        status: "Optimized",
      },
    ],
    optimizerRecommendation: {
      title: "Prune Hot Leakage Corner",
      timeDelta: "-70 ms",
      riskDelta: "+0.1 DPM",
      description: "Room-temperature leakage margin reliably predicts elevated temperature performance.",
    },
    setupDetails: {
      instrument: "PPMU per-pin, ganged mode available",
      limits: "Ileak <= 10.0 uA",
      onFail: "Reject die",
      parallelSites: 8,
    },
    throughputImpact: {
      annualTesterHours: "117 tester hours a year at 48M units",
      selectionSaving: "-70 ms saved per die",
      measureRatio: "Reduced from 118 ms to 48 ms",
    },
    calcSavedMs: (budget) => {
      const norm = Math.min(1, Math.max(0, budget / 0.05));
      if (budget <= 0.05) {
        return Math.round(50 + norm * 20);
      }
      const excess = Math.min(1, (budget - 0.05) / 0.15);
      return Math.round(70 + excess * 15);
    },
  },
  {
    id: "pll_lock",
    label: "PLL lock",
    flowCode: "B09",
    flowOrder: 9,
    instrumentHeader: "Time-interval analyzer",
    baselineMs: 90,
    nominalSavedMs: 0,
    correlatedAgents: [
      {
        id: "stil",
        name: "STIL Setup",
        parameter: "Clock Waveform Stabilization",
      },
    ],
    primaryParameter: "Phase-Locked Loop Lock Time & Clock Jitter Stabilization",
    parameterDefinition:
      "Analog frequency synthesis lock test ensuring the internal voltage-controlled oscillator (VCO) achieves phase lock to the reference clock within specified microsecond limits.",
    optimizationMechanism:
      "Analog hardware physical settling time. Cannot be pruned (0 ms saved) without risking loss of synchronization and corrupted high-speed clock vectors.",
    evidence:
      "Reference Artifact (Claude #tto) parameter: baseline 90 ms, saved: 0 ms. Cites physical VCO lock time.",
    canPrune: false,
    isHardwareReference: true,
    candidateAction: "Candidate",
    status: "pass",
    lotTested: 15605,
    lotPass: 15591,
    lotFail: 14,
    lotFailRate: "0.09%",
    lotExpectedFail: 16,
    lotFailLimit: 28,
    failsCaught12M: 1230,
    failsCaughtPct: "per 1.2M units · 0.10%",
    caughtOnlyHere: 1190,
    caughtOnlyHerePct: "97% of this block's fails",
    subTestsLot: [
      {
        name: "VCO free-run center frequency",
        tested: 15605,
        pass: 15597,
        fail: 8,
        expected: 9.2,
        limit: 16,
        result: "Pass",
      },
      {
        name: "Lock acquisition time (<50 us)",
        tested: 15605,
        pass: 15600,
        fail: 5,
        expected: 5.1,
        limit: 11,
        result: "Pass",
      },
      {
        name: "Phase jitter at 2.4 GHz",
        tested: 15605,
        pass: 15604,
        fail: 1,
        expected: 1.7,
        limit: 5,
        result: "Pass",
      },
    ],
    failsBySite: [2, 2, 2, 1, 2, 2, 2, 1],
    flowPosition: {
      startMs: 2130,
      endMs: 2220,
      runsAfter: "Func @Vmin",
      runsBefore: "ADC linearity",
    },
    timeBreakdown: {
      setupMs: 10,
      setupPct: 11,
      settleMs: 45,
      settlePct: 50,
      measureMs: 25,
      measurePct: 28,
      transferMs: 7,
      transferPct: 8,
      computeMs: 3,
      computePct: 3,
    },
    subTestsConfig: [
      {
        subId: "9.1",
        name: "VCO frequency locking",
        conditions: "Phase detector settling window",
        timeMs: 50,
        afterMs: 50,
        fails12M: 780,
        onlyHere: 760,
        status: "Keep",
      },
      {
        subId: "9.2",
        name: "Clock jitter verification",
        conditions: "Cycle-to-cycle jitter histogram",
        timeMs: 40,
        afterMs: 40,
        fails12M: 450,
        onlyHere: 430,
        status: "Keep",
      },
    ],
    optimizerRecommendation: {
      title: "Physical VCO Settling Retained",
      timeDelta: "0 ms",
      riskDelta: "0.0 DPM",
      description: "PLL analog settling requires fixed hardware time before stable clock distribution.",
    },
    setupDetails: {
      instrument: "Time-interval analyzer",
      limits: "Lock time <= 50.0 us, Jitter <= 8.0 ps RMS",
      onFail: "Reject die",
      parallelSites: 8,
    },
    throughputImpact: {
      annualTesterHours: "150 tester hours a year at 48M units",
      selectionSaving: "0 ms (physical analog requirement)",
      measureRatio: "Settle is 50% of block time",
    },
    calcSavedMs: () => 0,
  },
  {
    id: "continuity",
    label: "Continuity",
    flowCode: "B01",
    flowOrder: 1,
    instrumentHeader: "PPMU, 64-pin IO parallel",
    baselineMs: 42,
    nominalSavedMs: 0,
    correlatedAgents: [],
    primaryParameter: "Tester Pin Electronics Diode Clamp Continuity",
    parameterDefinition:
      "Initial open/short test forcing low current through protection diodes on every signal and power pin to confirm physical electrical probe-to-pad contact before applying full VDD.",
    optimizationMechanism:
      "Safety-critical hardware contact verification. Running this test protects expensive probe cards and tester channels from short-circuit damage. Strictly non-prunable (0 ms saved).",
    evidence:
      "Reference Artifact (Claude #tto) parameter: baseline 42 ms, saved: 0 ms. Essential tester hardware protection standard.",
    canPrune: false,
    isHardwareReference: true,
    candidateAction: "Keep",
    status: "fail", // Shows Fail alert in lot review matching screenshot
    lotTested: 16000,
    lotPass: 15808,
    lotFail: 192,
    lotFailRate: "1.20%",
    lotExpectedFail: 71,
    lotFailLimit: 97,
    failsCaught12M: 5370,
    failsCaughtPct: "per 1.2M units · 0.45%",
    caughtOnlyHere: 5370,
    caughtOnlyHerePct: "100% of this block's fails",
    subTestsLot: [
      {
        name: "VDD diode clamp open test",
        tested: 16000,
        pass: 15877,
        fail: 123,
        expected: 53.0,
        limit: 72,
        result: "Fail", // Highlighted failure
      },
      {
        name: "VSS ground return continuity",
        tested: 16000,
        pass: 15951,
        fail: 49,
        expected: 14.5,
        limit: 22,
        result: "Fail",
      },
      {
        name: "Signal pin diode clamp test",
        tested: 16000,
        pass: 15980,
        fail: 20,
        expected: 3.5,
        limit: 8,
        result: "Fail",
      },
    ],
    failsBySite: [14, 12, 13, 11, 12, 130, 12, 10], // 68% of fails on Site 6 matching screenshot alert!
    flowPosition: {
      startMs: 0,
      endMs: 42,
      runsAfter: "Start of Test Program",
      runsBefore: "Leakage",
    },
    timeBreakdown: {
      setupMs: 4,
      setupPct: 10,
      settleMs: 6,
      settlePct: 14,
      measureMs: 26,
      measurePct: 62,
      transferMs: 4,
      transferPct: 10,
      computeMs: 2,
      computePct: 4,
    },
    subTestsConfig: [
      {
        subId: "1.1",
        name: "PPMU contact clamp -100uA",
        conditions: "Parallel 64-pin diode clamp verify",
        timeMs: 25,
        afterMs: 25,
        fails12M: 3820,
        onlyHere: 3820,
        status: "Keep",
      },
      {
        subId: "1.2",
        name: "Short circuit detection +100uA",
        conditions: "Parallel ground return continuity",
        timeMs: 17,
        afterMs: 17,
        fails12M: 1550,
        onlyHere: 1550,
        status: "Keep",
      },
    ],
    optimizerRecommendation: {
      title: "Tester Channel Protection Non-Prunable",
      timeDelta: "0 ms",
      riskDelta: "0.0 DPM",
      description: "Must execute before power supplies turn on to protect probe needles and tester channels.",
    },
    setupDetails: {
      instrument: "PPMU, 64-pin IO parallel",
      limits: "-0.8V <= Vclamp <= -0.2V",
      onFail: "Flag contact issue, abort if open",
      parallelSites: 8,
    },
    throughputImpact: {
      annualTesterHours: "70 tester hours a year at 48M units",
      selectionSaving: "0 ms (mandatory tester safety)",
      measureRatio: "Measure is 62% of block time",
    },
    calcSavedMs: () => 0,
  },
];

/** Chronological flow order array for the Block pass/fail status table and Block details grid */
export const FLOW_ORDER_BLOCKS = [...TEST_BLOCKS].sort((a, b) => a.flowOrder - b.flowOrder);

export interface AgentCorrelationSummary {
  agentId: string;
  name: string;
  acronym: string;
  role: string;
  primaryParameters: string[];
  testBlocksImpacted: string[];
  nominalSavedMs: number;
  maxSavedMs: number;
  mechanism: string;
  evidenceSource: string;
  kpiContribution: string;
}

export const ALL_EIGHT_AGENTS_CORRELATION: AgentCorrelationSummary[] = [
  {
    agentId: "shmoo",
    name: "M-BIST Shmoo",
    acronym: "SHM",
    role: "Operating Margin & Fmax Search Optimization Engine",
    primaryParameters: ["Fmax vs VDD", "Vmin Threshold", "RANSAC Slope & Intercept", "Margin Guardbands"],
    testBlocksImpacted: ["Fmax search", "Func @Vmin", "MBIST"],
    nominalSavedMs: 300,
    maxSavedMs: 340,
    mechanism:
      "RANSAC linear regression boundary extraction tracks the physical operating boundary directly, skipping exhaustive 2D grid test points across interior pass/fail coordinates.",
    evidenceSource:
      "tools/shmoo_ml/src/ml/model.py (RANSAC + LightGBM Shmoo boundary classifier); README.md.",
    kpiContribution: "96.4% Shmoo efficiency · 92.5% characterization speedup",
  },
  {
    agentId: "test_time",
    name: "Vector Memory",
    acronym: "TTO",
    role: "LSTM STIL Scan Vector Compression & VRAM Optimizer",
    primaryParameters: ["Scan Vector Depth", "VRAM Buffer Usage (MB)", "LSTM State Transitions"],
    testBlocksImpacted: ["Scan ATPG"],
    nominalSavedMs: 0,
    maxSavedMs: 206,
    mechanism:
      "LSTM sequence compressor optimizes STIL scan vector depth, reducing test time by 39.65% (24.84 ms → 14.99 ms) and peak vector memory from 14.3 MB to 8.63 MB.",
    evidenceSource:
      "tools/ate_frontend/src/lib/testTimeDemo.ts; tools/test_time_opt/client/src/CostSavingsPanel.jsx.",
    kpiContribution: "39.65% scan vector compression · 5.67 MB VRAM saved",
  },
  {
    agentId: "log_analyzer",
    name: "Log Analyzer - Engineering",
    acronym: "LGA",
    role: "Adaptive Scan Pattern Recommendation & Early Fail Abort",
    primaryParameters: ["Pattern Failure Probability", "Compare Record Fault Coverage", "Stop-on-First-Fail"],
    testBlocksImpacted: ["Scan ATPG"],
    nominalSavedMs: 0,
    maxSavedMs: 160,
    mechanism:
      "Ranks 200 scan patterns per die by defect probability; failing dies encounter defects in early patterns (top 5-10%), triggering instant early-abort termination.",
    evidenceSource:
      "log analyzer/log analyzer/adaptive_scan_agent/src/api/app.py; die_level.csv; pattern_level.csv.",
    kpiContribution: "31.0% pattern count reduction · 0 false escapes",
  },
  {
    agentId: "dtl",
    name: "Dynamic Test Limits (DTL)",
    acronym: "DTL",
    role: "3-Month Temporal Drift Tracking & Parametric Condition Pruning",
    primaryParameters: ["COND_HOT_HIGHV (Vmax)", "T_IDDQ (50uA)", "T_SUPPLY_CURRENT (Leakage)", "T_CONTACT_R"],
    testBlocksImpacted: ["Func @Vmax", "IDDQ", "Leakage", "DC parametric", "Func @Vmin"],
    nominalSavedMs: 570, // 360 (Vmax) + 140 (IDDQ) + 70 (Leakage)
    maxSavedMs: 615,
    mechanism:
      "M2 Counterfactual Pruning Engine: verifies room-temperature nominal condition (COND_RT_NOM) margin against GRU/RLS recommended dynamic limits; safely skips redundant Vmax, secondary IDDQ, and high-temp leakage.",
    evidenceSource:
      "tools/dtl/src/dtl_agent/analysis/cost_savings.py (Mechanism M2 condition pruning); config/constants.py.",
    kpiContribution: "570 ms nominal parametric test time eliminated",
  },
  {
    agentId: "retest",
    name: "Retest Reduction",
    acronym: "RTR",
    role: "XGBoost Retest-Benefit Prediction & Tester Recovery",
    primaryParameters: ["P(RETEST_BENEFICIAL)", "Threshold (0.30)", "Persistent vs Contact Fails"],
    testBlocksImpacted: ["Retest Pass Reduction", "Leakage", "MBIST"],
    nominalSavedMs: 0,
    maxSavedMs: 142,
    mechanism:
      "Estimates event-level probability that a failed die will recover upon second testing; skips wasteful retest on true physical defects while preserving genuine socket contact recoveries.",
    evidenceSource:
      "tools/retest_reduction/PROJECT_SPECIFICATION.md; retest_ai/api/main.py; ate_backend.py.",
    kpiContribution: "22.4% retest reduction · 142.5 hours tester time recovered",
  },
  {
    agentId: "stil",
    name: "STIL Test Setup",
    acronym: "STL",
    role: "CUDA GBC Clock Skew & Test Setup Cycle Optimizer",
    primaryParameters: ["TEST_SETUP Clock Vectors", "IEEE 1687 SIB Network Access", "TDR Scan Vectors"],
    testBlocksImpacted: ["Scan ATPG", "MBIST", "PLL lock"],
    nominalSavedMs: 0,
    maxSavedMs: 45,
    mechanism:
      "Strips duplicate setup clock pulses, dual-reset transitions, and redundant idle padding vectors prior to MBIST and ATPG execution, minimizing test protocol initialization overhead.",
    evidenceSource:
      "still/still/dashboard/optimize_setup.py; cuda_gbc.py; STIL-dashboard-user-guide.pdf.",
    kpiContribution: "18.2% test setup clock cycle elimination",
  },
  {
    agentId: "ra_advisor",
    name: "RA Advisor",
    acronym: "RAA",
    role: "BISR / BIRA Spatial Geometry Defect Repair Optimizer",
    primaryParameters: ["Fail Bitmap Geometries", "Spare Row/Col Budget", "LightGBM Repair Strategy"],
    testBlocksImpacted: ["MBIST"],
    nominalSavedMs: 0,
    maxSavedMs: 103,
    mechanism:
      "Spatial feature extraction from fail bitmaps + LightGBM repair prediction replaces trial-and-error sequential search (150ms legacy search → 2.0ms AI inference + 45ms direct pass = 47ms).",
    evidenceSource:
      "tools/ra_advisor/frontend/src/components/TimingComparison.tsx; tools/ra_advisor/README.md.",
    kpiContribution: "103.0 ms saved per repaired die · 100% repair feasibility",
  },
  {
    agentId: "yield",
    name: "Yield Advisor",
    acronym: "YLD",
    role: "First Pass Yield (FPY) Protection & Pareto Defect Recovery",
    primaryParameters: ["First Pass Yield (FPY)", "Failure Bin Pareto", "Wafer Spatial Defect Patterns"],
    testBlocksImpacted: ["Overall Escape-Risk Guardbanding", "Wafer Test Allocation"],
    nominalSavedMs: 0,
    maxSavedMs: 0,
    mechanism:
      "Monitors overall wafer yield, spatial clusters, and test escape risk to guarantee that test time pruning does not compromise customer quality or cause reliability escapes.",
    evidenceSource:
      "Yeild-Adivisor/Yeild-Adivisor-main/README.md; ate_backend.py (Yield Improvement +3.8%, 99.1% escape prevention).",
    kpiContribution: "+3.8% FPY improvement · 99.1% escape prevention compliance",
  },
];

export interface EscapeRiskPreset {
  value: number;
  label: string;
  ppm: number;
  description: string;
  badge: string;
}

export const ESCAPE_RISK_PRESETS: EscapeRiskPreset[] = [
  {
    value: 0.0,
    label: "Zero-Risk Baseline",
    ppm: 0,
    description: "Strict 100% execution: all parametric corners, functional tests, and scan patterns run without pruning.",
    badge: "0 ppm",
  },
  {
    value: 0.05,
    label: "Production Standard",
    ppm: 50,
    description: "Nominal Claude reference artifact setting: Fmax RANSAC, DTL condition pruning (Func @Vmax, IDDQ, Leakage), and ADC subsampling.",
    badge: "50 ppm (Reference)",
  },
  {
    value: 0.1,
    label: "Consumer High-Throughput",
    ppm: 100,
    description: "Activates LSTM scan pattern compression and RA Advisor memory test acceleration for high-volume consumer silicon.",
    badge: "100 ppm",
  },
  {
    value: 0.2,
    label: "Aggressive Fast-Binning",
    ppm: 200,
    description: "Maximum throughput wafer probe: full adaptive scan pattern reordering, deep condition pruning, and early fail abort.",
    badge: "200 ppm",
  },
];
