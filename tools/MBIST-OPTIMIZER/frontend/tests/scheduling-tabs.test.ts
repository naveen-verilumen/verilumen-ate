import { test } from "vitest";
import assert from "node:assert/strict";
import { matchRoutes } from "react-router-dom";
import { isSchedulingNavActive, schedulingTabFromPath } from "../src/features/scheduling/tabs.ts";

test("scheduling tabs", () => {
  const routes = [
    { path: "/scheduling/constraints" },
    { path: "/scheduling/analytics/*" },
    { path: "/scheduling/analytics" },
    { path: "/scheduling/overview" },
    { path: "/scheduling/*" },
    { path: "/scheduling" },
  ];

  function matched(pathname: string): string {
    const matches = matchRoutes(routes, pathname);
    assert.ok(matches, pathname);
    return matches.map((match) => match.route.path ?? "index").join(">");
  }

  assert.equal(schedulingTabFromPath("/scheduling"), "overview");
  assert.equal(schedulingTabFromPath("/scheduling/overview"), "overview");
  assert.equal(schedulingTabFromPath("/scheduling/analytics"), "overview");
  assert.equal(schedulingTabFromPath("/scheduling/comparison"), "comparison");
  assert.equal(schedulingTabFromPath("/scheduling/sessions"), "sessions");
  assert.equal(schedulingTabFromPath("/scheduling/models"), "models");
  assert.equal(schedulingTabFromPath("/scheduling/training"), "training");
  assert.equal(schedulingTabFromPath("/scheduling/refinement"), "refinement");
  assert.equal(schedulingTabFromPath("/scheduling/advanced"), "advanced");
  assert.equal(schedulingTabFromPath("/scheduling/constraints"), "overview");

  assert.equal(isSchedulingNavActive("/scheduling"), true);
  assert.equal(isSchedulingNavActive("/scheduling/comparison"), true);
  assert.equal(isSchedulingNavActive("/scheduling/analytics"), true);
  assert.equal(isSchedulingNavActive("/scheduling/constraints"), false);
  assert.equal(isSchedulingNavActive("/dataset"), false);

  assert.equal(matched("/scheduling"), "/scheduling");
  assert.equal(matched("/scheduling/comparison"), "/scheduling/*");
  assert.equal(matched("/scheduling/sessions"), "/scheduling/*");
  assert.equal(matched("/scheduling/models"), "/scheduling/*");
  assert.equal(matched("/scheduling/training"), "/scheduling/*");
  assert.equal(matched("/scheduling/refinement"), "/scheduling/*");
  assert.equal(matched("/scheduling/advanced"), "/scheduling/*");
  assert.equal(matched("/scheduling/constraints"), "/scheduling/constraints");
  assert.equal(matched("/scheduling/analytics"), "/scheduling/analytics");
  assert.equal(matched("/scheduling/analytics/saved"), "/scheduling/analytics/*");
  assert.equal(matched("/scheduling/overview"), "/scheduling/overview");
  assert.equal(matched("/scheduling/not-a-tab"), "/scheduling/*");
});
