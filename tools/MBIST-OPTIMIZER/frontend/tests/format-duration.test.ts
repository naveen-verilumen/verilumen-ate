import { test } from "vitest";
import assert from "node:assert/strict";
import { formatDuration, formatLabeledDuration, formatStoredDuration, toMilliseconds } from "../src/utils/formatDuration.ts";

test("format duration", () => {
  assert.equal(formatDuration(0.22, "us"), "0.00022 ms");
  assert.equal(formatDuration(1, "ns"), "0.000001 ms");
  assert.equal(formatDuration(46.858, "ms"), "46.858 ms");
  assert.equal(formatDuration(3.175, "ms"), "3.175 ms");
  assert.equal(formatDuration(41.45152, "ms"), "41.45152 ms");
  assert.equal(formatDuration(1, "s"), "1,000 ms");
  assert.equal(formatDuration(0, "ms"), "0 ms");
  assert.equal(formatDuration(null, "us"), "—");
  assert.equal(formatDuration(Number.NaN, "ms"), "—");
  assert.equal(formatDuration(0.00022, "ms"), "0.00022 ms");
  assert.equal(formatDuration(28.16, "us"), "0.02816 ms");
  assert.equal(formatDuration(0.05, "us"), "0.00005 ms");
  assert.equal(formatDuration(0.44, "us"), "0.00044 ms");
  assert.equal(formatLabeledDuration(46.858, "ms"), "46.858 ms");
  assert.equal(formatLabeledDuration(28.16, "µs"), "0.02816 ms");
  assert.equal(formatStoredDuration("(blank)", "ms"), "—");
  assert.equal(formatStoredDuration("3.175", "ms"), "3.175 ms");
  assert.equal(toMilliseconds(0.22, "us"), 0.00022);
  assert.equal(toMilliseconds(toMilliseconds(0.22, "us"), "ms"), 0.00022);
});
