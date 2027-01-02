import { describe, expect, it } from "vitest";
import { NO_AD_REPORT_FILTERS, adReportQuery, addOneUtcDay, countAdReportFilters } from "./types";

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
      end: "2027-01-01T00:00:00Z",
      link_id: "7",
      evidence: "tagged_link",
      channel: "web",
      currency: "RUB",
    });
  });

  it("advances end date by one UTC day so single-day ranges are half-open", () => {
    const singleDay = adReportQuery({
      ...NO_AD_REPORT_FILTERS,
      start: "2026-12-15",
      end: "2026-12-15",
    });
    expect(singleDay.get("start")).toBe("2026-12-15T00:00:00Z");
    expect(singleDay.get("end")).toBe("2026-12-16T00:00:00Z");
    expect(addOneUtcDay("2024-02-28")).toBe("2024-02-29");
    expect(addOneUtcDay("2024-02-29")).toBe("2024-03-01");
    expect(addOneUtcDay("2026-02-28")).toBe("2026-03-01");
    expect(addOneUtcDay("2026-12-31")).toBe("2027-01-01");
    expect(addOneUtcDay("invalid")).toBe("invalid");
  });
});
