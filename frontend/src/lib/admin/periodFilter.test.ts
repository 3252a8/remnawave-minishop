import { describe, expect, it } from "vitest";

import { periodRange } from "./periodFilter";

const now = new Date(2026, 2, 10, 15, 30);
const local = (month: number, day: number) => new Date(2026, month - 1, day).toISOString();

describe("periodRange", () => {
  it("starts presets at a local midnight and leaves them open", () => {
    const range = (preset: "" | "today" | "7d" | "30d") =>
      periodRange({ preset, from: "2026-01-01", until: "2026-01-02" }, now);
    expect(range("")).toEqual({});
    expect(range("today")).toEqual({ start: local(3, 10) });
    expect(range("7d")).toEqual({ start: local(3, 4) });
    expect(range("30d")).toEqual({ start: local(2, 9) });
  });

  it("includes the last day of a custom period", () => {
    const range = (from: string, until: string) => periodRange({ preset: "custom", from, until });
    expect(range("2026-03-01", "2026-03-31")).toEqual({ start: local(3, 1), end: local(4, 1) });
    expect(range("2026-03-31", "2026-03-01")).toEqual({ start: local(3, 1), end: local(4, 1) });
    expect(range("2026-03-05", "")).toEqual({ start: local(3, 5) });
    expect(range("", "2026-03-05")).toEqual({ end: local(3, 6) });
    expect(range("", "")).toEqual({});
  });
});
