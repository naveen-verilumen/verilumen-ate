import { test } from "vitest";
import assert from "node:assert/strict";
import { MEMORY_TYPE_COLORS, memoryTypeColor } from "../src/features/dashboard/chartPresentation.ts";

test("overview charts", () => {
  const categories = ["SRAM_SP", "SRAM_DP", "RF_2P", "ROM"];
  assert.deepEqual(
    categories.map((name) => memoryTypeColor(name)),
    ["#6bc1f2", "#6ee7a8", "#c4b5fd", "#f2b155"],
  );
  assert.equal(new Set(categories.map((name) => memoryTypeColor(name))).size, 4);
  assert.equal(MEMORY_TYPE_COLORS.SRAM_SP, memoryTypeColor("SRAM_SP"));
  assert.equal(categories.includes(memoryTypeColor("OTHER")), false);
});
