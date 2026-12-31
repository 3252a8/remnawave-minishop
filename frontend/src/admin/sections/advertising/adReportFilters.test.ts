import { describe, expect, it } from "vitest";
import { NO_AD_REPORT_FILTERS, adReportQuery, countAdReportFilters } from "./types";

describe("campaign report filters", () => {
  it("counts only the filters that narrow the report", () => {
    expect(countAdReportFilters(NO_AD_REPORT_FILTERS)).toBe(0);
    expect(
      countAdReportFilters({ ...NO_AD_REPORT_FILTERS, periodMode: "cohort", channel: "bot" })
    ).toBe(2);
  });

  it("sends the same query for the report and its export", () => {
    expect(adReportQuery(NO_AD_REPORT_FILTERS).toString()).toBe("period_mode=events");
    const query = adReportQuery({
      periodMode: "cohort",
      start: "2026-12-01",
      end: "2026-12-31",
      link: "7",
      evidence: "tagged_link",
      channel: "web",
      currency: "rub",
    });
    expect(Object.fromEntries(query)).toEqual({
      period_mode: "cohort",
      start: "2026-12-01T00:00:00Z",
      end: "2026-12-31T00:00:00Z",
      link_id: "7",
      evidence: "tagged_link",
      channel: "web",
      currency: "RUB",
    });
  });
});
