import { describe, expect, it } from "vitest";
import {
  audienceSegmentCount,
  audienceSeries,
  isSourceSegment,
  isTariffSegment,
  lastRestoredDay,
  type AudienceSnapshot,
} from "./audienceBreakdown";

const day = (date: string, fields: Partial<AudienceSnapshot> = {}): AudienceSnapshot => ({
  date,
  total: 10,
  paid: 6,
  trial: 3,
  free: 1,
  tariffs: { basic: 5, "": 2 },
  tariffs_restored: false,
  sources: { self: 6, invited: 3, partner: 1 },
  sources_restored: false,
  ...fields,
});

describe("audienceBreakdown", () => {
  it("counts the whole audience, subscription types and tariffs", () => {
    const row = day("2026-12-01");
    const counts = ([null, "paid", "free", "trial", "tariff:basic", "no_tariff"] as const).map(
      (segment) => audienceSegmentCount(row, segment)
    );
    expect(counts).toEqual([10, 6, 1, 3, 5, 2]);
  });

  it("shows zero for a tariff nobody had and leaves days without a breakdown out", () => {
    const rows = [day("2026-12-01", { tariffs: undefined }), day("2026-12-02")];
    expect(audienceSeries(rows, "tariff:plus")).toEqual([
      { date: "2026-12-02", amount: 0, total: 10 },
    ]);
    expect(audienceSeries(rows, "paid")).toHaveLength(2);
  });

  it("keeps tariff keys that look like another segment apart", () => {
    const row = day("2026-12-01", { tariffs: { trial: 4, "tariff:x": 1 } });
    expect(audienceSegmentCount(row, "tariff:trial")).toBe(4);
    expect(audienceSegmentCount(row, "tariff:tariff:x")).toBe(1);
    expect(audienceSegmentCount(row, "tariff:constructor")).toBe(0);
    expect(
      audienceSegmentCount(day("2026-12-01", { tariffs: { constructor: 2 } }), "tariff:constructor")
    ).toBe(2);
  });

  it("tells tariffs from subscription types", () => {
    expect(isTariffSegment("tariff:basic")).toBe(true);
    expect(isTariffSegment("no_tariff")).toBe(true);
    expect(isTariffSegment("trial")).toBe(false);
    expect(isTariffSegment(null)).toBe(false);
  });

  it("counts users by where they came from", () => {
    const row = day("2026-12-01");
    expect(audienceSegmentCount(row, "source:invited")).toBe(3);
    expect(audienceSegmentCount(row, "source:ad")).toBe(0);
    expect(audienceSegmentCount(day("2026-12-01", { sources: null }), "source:self")).toBeNull();
    expect(isSourceSegment("source:partner")).toBe(true);
    expect(isSourceSegment("paid")).toBe(false);
    expect(isTariffSegment("source:self")).toBe(false);
  });

  it("reads the estimate of the breakdown that is shown", () => {
    const rows = [day("2026-12-01", { sources_restored: true }), day("2026-12-02")];
    const period = { min: "2026-12-01", max: "2026-12-02" };
    expect(lastRestoredDay(rows, period, "sources")).toBe("2026-12-01");
    expect(lastRestoredDay(rows, period, "tariffs")).toBeNull();
  });

  it("reports estimated days only when the period reaches them", () => {
    const rows = [
      day("2026-12-01", { tariffs_restored: true }),
      day("2026-12-02", { tariffs_restored: true }),
      day("2026-12-03"),
    ];
    const first = { min: "2026-12-01", max: "2026-12-01" };
    expect(lastRestoredDay(rows, first)).toBe("2026-12-01");
    expect(lastRestoredDay(rows, { min: "2026-12-02", max: "2026-12-03" })).toBe("2026-12-02");
    expect(lastRestoredDay(rows, { min: "2026-12-03", max: "2026-12-03" })).toBeNull();
    expect(lastRestoredDay(rows, null)).toBeNull();
    expect(lastRestoredDay([], first)).toBeNull();
  });
});
