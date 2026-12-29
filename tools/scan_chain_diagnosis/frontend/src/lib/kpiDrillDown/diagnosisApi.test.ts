import { describe, expect, it } from "vitest";
import { apiFooterLabel, patchDashboardReviewSummary } from "./diagnosisApi";
import type { DiagnosisDashboard } from "./diagnosisTypes";

describe("diagnosisApi helpers", () => {
  it("formats footer label with fallback", () => {
    expect(apiFooterLabel(null)).toBe("Data source: —");
    expect(
      apiFooterLabel({
        data_source: "fastapi-live",
        footer: "Data source: FastAPI",
      } as DiagnosisDashboard),
    ).toBe("Data source: FastAPI");
  });

  it("patches pending_reviews KPI from live review summary", () => {
    const dash = {
      data_source: "fastapi-live",
      kpis: [
        {
          id: "pending_reviews",
          section: "overview",
          label: "Pending Reviews",
          value: 10,
          status: "ok",
        },
      ],
    } as DiagnosisDashboard;

    const updated = patchDashboardReviewSummary(dash, {
      pending: 4,
      confirmed: 6,
      feedback_records: 8,
    });

    expect(updated.kpis[0].value).toBe(4);
    expect(updated.kpis[0].badge).toBe("6 confirmed · 8 verified feedback");
  });
});
