import { describe, expect, it } from "vitest";
import { dataAlignedTimeSplits } from "./chartAxisSplits.js";

const DAY = 86_400;

/** Chart x value for a YYYY-MM-DD bucket: 12:00 UTC, as AdminRevenueChart places points. */
function noon(iso: string): number {
  return Date.parse(`${iso}T12:00:00Z`) / 1000;
}

function isoOf(x: number): string {
  return new Date(x * 1000).toISOString().slice(0, 10);
}

function dailyRange(fromIso: string, days: number): number[] {
  const start = noon(fromIso);
  return Array.from({ length: days }, (_, index) => start + index * DAY);
}

describe("dataAlignedTimeSplits", () => {
  it("labels every other day when uPlot asks for a two-day step", () => {
    const xs = dailyRange("2026-04-29", 30);
    const splits = dataAlignedTimeSplits(xs, 2 * DAY);

    expect(splits).toHaveLength(15);
    expect(splits.every((x) => xs.includes(x))).toBe(true);
    expect(splits.slice(0, 3).map(isoOf)).toEqual(["2026-04-29", "2026-05-01", "2026-05-03"]);
  });

  it("labels each point when the step is shorter than the data step", () => {
    const xs = [noon("2026-03-02"), noon("2026-03-09"), noon("2026-03-16"), noon("2026-03-23")];
    expect(dataAlignedTimeSplits(xs, 5 * DAY)).toEqual(xs);
  });

  it("keeps uPlot's spacing for a coarser step over weekly points", () => {
    const xs = [0, 1, 2, 3, 4, 5].map((week) => noon("2026-03-02") + week * 7 * DAY);
    expect(dataAlignedTimeSplits(xs, 10 * DAY)).toEqual([xs[0], xs[2], xs[4]]);
  });

  it("treats short calendar months as one month step", () => {
    const months = ["2026-01-01", "2026-02-01", "2026-03-01", "2026-04-01", "2026-05-01"];
    const xs = months.map(noon);

    expect(dataAlignedTimeSplits(xs, 30 * DAY).map(isoOf)).toEqual(months);
    expect(dataAlignedTimeSplits(xs, 60 * DAY).map(isoOf)).toEqual([
      "2026-01-01",
      "2026-03-01",
      "2026-05-01",
    ]);
  });

  it("puts month-step labels of daily points on the first of each month", () => {
    const xs = dailyRange("2026-04-29", 100);
    expect(dataAlignedTimeSplits(xs, 30 * DAY).map(isoOf)).toEqual([
      "2026-05-01",
      "2026-06-01",
      "2026-07-01",
      "2026-08-01",
    ]);
  });

  it("puts month-step labels of weekly points on each month's first week", () => {
    const xs = Array.from({ length: 10 }, (_, week) => noon("2026-03-02") + week * 7 * DAY);
    expect(dataAlignedTimeSplits(xs, 30 * DAY).map(isoOf)).toEqual(["2026-04-06", "2026-05-04"]);
  });

  it("puts year-step labels on the first point of each year", () => {
    const xs = ["2024-11-01", "2024-12-01", "2025-01-01", "2025-06-01", "2026-01-01"].map(noon);
    expect(dataAlignedTimeSplits(xs, 365 * DAY).map(isoOf)).toEqual(["2025-01-01", "2026-01-01"]);
  });

  it("falls back to every point and handles tiny series", () => {
    expect(dataAlignedTimeSplits([], DAY)).toEqual([]);
    expect(dataAlignedTimeSplits([noon("2026-05-01")], DAY)).toEqual([noon("2026-05-01")]);
    expect(dataAlignedTimeSplits([noon("2026-05-03"), noon("2026-05-20")], 30 * DAY)).toEqual([
      noon("2026-05-03"),
    ]);
  });
});
