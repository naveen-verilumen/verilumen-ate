import { test } from "vitest";
import assert from "node:assert/strict";
import type { ChartSpec } from "../src/types/api.ts";
import { distributionInsight, marchTimeInsight } from "../src/features/dashboard/insights.ts";

test("overview insights", () => {
  const types: ChartSpec = {
    id: "memory-type",
    title: "Memory type",
    unit: "memories",
    note: "",
    points: [
      { name: "SRAM_SP", value: 705 },
      { name: "RF_2P", value: 316 },
      { name: "SRAM_DP", value: 122 },
      { name: "ROM", value: 57 },
    ],
  };

  const typeText = distributionInsight(types, "memory type", "The scheduler assigns this inventory.");
  assert.match(typeText, /SRAM_SP is the largest memory type: 705 of 1,200/);
  assert.match(typeText, /The scheduler assigns this inventory/);
  assert.equal(typeText.includes("correlation"), false);

  const tied: ChartSpec = {
    id: "controller",
    title: "Controller",
    unit: "memories",
    note: "",
    points: [
      { name: "CTRL44", value: 29 },
      { name: "CTRL26", value: 29 },
      { name: "CTRL45", value: 28 },
    ],
  };
  assert.match(
    distributionInsight(tied, "controller", "Stored controller_id values."),
    /CTRL44 and CTRL26 are the largest controller: 29 of 86/,
  );

  assert.equal(distributionInsight(undefined, "fault type", "unused"), "No data was returned for this chart.");
  assert.equal(distributionInsight({ ...types, points: [] }, "fault type", "unused"), "No data was returned for this chart.");

  const march: ChartSpec = {
    id: "march-ss-time",
    title: "March SS time",
    unit: "memories",
    note: "",
    points: [{ name: "MEM_SRAM_B0", value: 3.60448 }],
    average: 1.952,
    median: 1.577,
    maximum: 3.604,
  };
  const marchText = marchTimeInsight(march);
  assert.match(marchText, /24 PMIC-7A memory instances/);
  assert.match(marchText, /0\.451 ms.*3\.604 ms/);
  assert.match(marchText, /46\.858 ms/);
  assert.equal(marchTimeInsight({ ...march, points: [], average: null }), "No per-memory March SS times were returned.");
});
