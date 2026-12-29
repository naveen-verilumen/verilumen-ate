import { test } from "vitest";
import assert from "node:assert/strict";
import {
  computeSupplyPresetLimits,
  extractDiscoveredSupplies,
} from "../src/services/memoryProfiles.ts";
import {
  buildSupplyHeadroomRows,
  getDefaultSupplyInputsForDataset,
  parseAndValidateSupplyPowerLimits,
} from "../src/features/scheduling/analytics/supplyPowerHeadroom.ts";
import type { PMICScheduleResponse } from "../src/types/pmicScheduling.ts";

test("supply power headroom", () => {
  // 1. Dynamic supply discovery from profile records (arbitrary supply IDs)
  const discovered = extractDiscoveredSupplies([
    {
      controller_id: { value: "CTRL_SRAM_1" },
      power_domain_id: { value: "VDD_CORE" },
      active_power_mw: { value: 4.5 },
      leakage_power_mw: { value: 0.05 },
    },
    {
      controller_id: { value: "CTRL_SRAM_0" },
      power_domain_id: { value: "VDD_CORE" },
      active_power_mw: { value: 4.5 },
      leakage_power_mw: { value: 0.05 },
    },
    {
      controller_id: { value: "CTRL_SEQ_0" },
      power_domain_id: { value: "VDD_AON" },
      active_power_mw: { value: 1.8 },
      leakage_power_mw: { value: 0.05 },
    },
    {
      controller_id: { value: "CTRL_ANA_0" },
      power_domain_id: { value: "VDD_IO_ANA" },
      active_power_mw: { value: 2.2 },
      leakage_power_mw: { value: 0.02 },
    },
  ]);
  assert.deepEqual(
    discovered.map((s) => [s.supplyId, s.memoryCount, s.controllers, s.presetLimitsMw]),
    [
      ["VDD_AON", 1, ["CTRL_SEQ_0"], [1.8]],
      ["VDD_CORE", 2, ["CTRL_SRAM_0", "CTRL_SRAM_1"], [9.0]],
      ["VDD_IO_ANA", 1, ["CTRL_ANA_0"], [2.2]],
    ],
  );

  // Exactly one dataset-derived preset per supply, aggregating multiple controllers on VDD_CORE
  assert.deepEqual(
    computeSupplyPresetLimits([
      { active: [4.5, 4.5, 4.5, 4.5], leakage: [0.05, 0.05, 0.05, 0.05] },
      { active: [4.5, 4.5, 4.5, 4.5], leakage: [0.05, 0.05, 0.05, 0.05] },
    ]),
    [9.3],
  );

  // 2. Limit validation
  const badBoth = parseAndValidateSupplyPowerLimits("-5", { VDD_CORE: "0", VDD_AON: "2.0" });
  assert.equal(badBoth.hasAnyError, true);
  assert.ok(badBoth.globalError);
  assert.ok(badBoth.supplyErrors.VDD_CORE);
  assert.equal(badBoth.supplyErrors.VDD_AON, undefined);

  const supOnlyValid = parseAndValidateSupplyPowerLimits("", { VDD_CORE: "6.0", VDD_AON: "" });
  assert.equal(supOnlyValid.hasAnyError, false);
  assert.equal(supOnlyValid.globalLimitMw, null);
  assert.deepEqual(supOnlyValid.supplyCapsMw, { VDD_CORE: 6.0 });

  // 3. Headroom row calculation (Active vs Total, uncapped supplies never get invented headroom)
  const sampleSchedule: PMICScheduleResponse = {
    algorithm: "cpsat",
    algorithm_type: "exact_optimizer",
    scenario_id: "custom_11.00mw_supply_total",
    scenario_label: "User Total Power Limit",
    feasibility_status: "OPTIMAL",
    solver_status: "OPTIMAL",
    optimality_claim: "Proven optimal.",
    rejection_reason: null,
    session_count: 2,
    total_makespan_ms: 5.0,
    total_makespan_us: 5000.0,
    peak_power_mw: 6.5,
    power_limit_mode: "total",
    peak_total_power_mw: 7.1,
    supply_power_headroom_mw: { VDD_CORE: 1.15 },
    supply_peak_active_power_mw: { VDD_AON: 1.8, VDD_CORE: 4.5, VDD_IO_ANA: 2.2 },
    supply_peak_total_power_mw: { VDD_AON: 1.99, VDD_CORE: 4.85, VDD_IO_ANA: 2.34 },
    sessions: [
      {
        session_index: 1,
        memory_ids: ["M1", "M2"],
        controller_ids: ["CTRL_SRAM_0", "CTRL_SEQ_0"],
        power_domains: ["VDD_CORE", "VDD_AON"],
        memory_powers_mw: [4.5, 1.8],
        duration_ms: 3.0,
        duration_us: 3000.0,
        total_power_mw: 6.3,
        global_headroom_mw: null,
        domain_power_mw: { VDD_CORE: 4.5, VDD_AON: 1.8 },
        domain_headroom_mw: {},
      },
      {
        session_index: 2,
        memory_ids: ["M3"],
        controller_ids: ["CTRL_ANA_0"],
        power_domains: ["VDD_IO_ANA"],
        memory_powers_mw: [2.2],
        duration_ms: 2.0,
        duration_us: 2000.0,
        total_power_mw: 2.2,
        global_headroom_mw: null,
        domain_power_mw: { VDD_IO_ANA: 2.2 },
        domain_headroom_mw: {},
      },
    ],
    validation: {
      is_valid: true,
      complete_coverage: true,
      zero_omissions: true,
      zero_duplicates: true,
      controller_exclusivity_satisfied: true,
      global_power_satisfied: true,
      domain_power_satisfied: true,
      supply_power_satisfied: true,
      violations: [],
    },
    optimization_runtime_s: 0.01,
    theoretical_asynch_lower_bound_ms: 3.0,
    theoretical_serial_baseline_ms: 8.0,
    time_savings_vs_serial_pct: 37.5,
    silicon_disclaimer: "Synthetic.",
  };

  const rows = buildSupplyHeadroomRows(discovered, sampleSchedule, { VDD_CORE: 6.0 }, "total");
  assert.equal(rows.length, 3);
  assert.equal(rows[0].supplyId, "VDD_AON");
  assert.equal(rows[0].configuredLimitMw, null);
  assert.equal(rows[0].remainingHeadroomMw, null);
  assert.equal(rows[0].scheduledPeakActiveMw, 1.8);
  assert.equal(rows[0].scheduledPeakTotalMw, 1.99);

  assert.equal(rows[1].supplyId, "VDD_CORE");
  assert.deepEqual(rows[1].controllers, ["CTRL_SRAM_0", "CTRL_SRAM_1"]);
  assert.equal(rows[1].configuredLimitMw, 6.0);
  assert.equal(rows[1].scheduledPeakActiveMw, 4.5);
  assert.equal(rows[1].scheduledPeakTotalMw, 4.85);
  assert.equal(rows[1].remainingHeadroomMw, 1.15);

  // 4. PMIC-7A-SYNTH-V1.2 default supply limits (not applied to other datasets)
  assert.deepEqual(
    getDefaultSupplyInputsForDataset("PMIC-7A-SYNTH-V1.2", discovered),
    { VDD_AON: "2.0", VDD_CORE: "10.0", VDD_IO_ANA: "2.5" },
  );
  assert.deepEqual(getDefaultSupplyInputsForDataset("SOC-ALT-V2", discovered), {});

  // 5. Negative headroom is preserved and never hidden
  const negSchedule: PMICScheduleResponse = {
    ...sampleSchedule,
    supply_power_headroom_mw: { VDD_AON: -0.1 },
  };
  const negRows = buildSupplyHeadroomRows(discovered, negSchedule, { VDD_AON: 1.89 }, "total");
  assert.equal(negRows[0].remainingHeadroomMw, -0.1);

  // 6. Configured supply limits remain separate from modeled peak demand across hydration/refresh
  const pmicAonPreset = computeSupplyPresetLimits([
    { active: [1.8, 0.9, 1.8, 0.9], leakage: [0.05, 0.05, 0.05, 0.09] },
  ]);
  const pmicIoPreset = computeSupplyPresetLimits([
    { active: [2.2, 1.5, 2.2, 1.5], leakage: [0.04, 0.04, 0.04, 0.06] },
  ]);
  assert.deepEqual(pmicAonPreset, [1.99]);
  assert.deepEqual(pmicIoPreset, [2.34]);

  const refreshedDefaults = getDefaultSupplyInputsForDataset("PMIC-7A-SYNTH-V1.2", discovered);
  assert.deepEqual(refreshedDefaults, { VDD_AON: "2.0", VDD_CORE: "10.0", VDD_IO_ANA: "2.5" });
  const editedValidation = parseAndValidateSupplyPowerLimits("", {
    ...refreshedDefaults,
    VDD_CORE: "8.75",
  });
  assert.deepEqual(editedValidation.supplyCapsMw, {
    VDD_AON: 2.0,
    VDD_CORE: 8.75,
    VDD_IO_ANA: 2.5,
  });
  // Re-reading defaults simulates clean page reload without mutating preset arrays
  assert.deepEqual(getDefaultSupplyInputsForDataset("PMIC-7A-SYNTH-V1.2", discovered), {
    VDD_AON: "2.0",
    VDD_CORE: "10.0",
    VDD_IO_ANA: "2.5",
  });
});
