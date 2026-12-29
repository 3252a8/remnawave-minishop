import { describe, expect, it } from "vitest";
import { FORECAST_DAYS, growthForecast } from "./growthForecast";

const start = Date.UTC(2026, 0, 1);
const series = (count: number, value: (day: number) => number) =>
  Array.from({ length: count }, (_, day) => ({
    date: new Date(start + day * 86_400_000).toISOString().slice(0, 10),
    amount: value(day),
  }));

describe("growthForecast", () => {
  it("continues steady growth without a range", () => {
    const forecast = growthForecast(series(200, (day) => 100 + day))!;
    expect(forecast.days).toHaveLength(FORECAST_DAYS);
    expect(forecast.days[0]).toEqual({ date: "2026-07-20", amount: 300, low: 300, high: 300 });
    expect(forecast.days[29]).toMatchObject({ date: "2026-08-18", amount: 329 });
    expect(forecast).toMatchObject({ now: 299, before: 269, typicalError: 0, wideError: 0 });
  });

  it("takes the range from its own past errors and never narrows it", () => {
    const forecast = growthForecast(series(260, (day) => 100 + 25 * Math.sin(day / 12)))!;
    const spread = forecast.days.map((day) => (day.high - day.amount) / day.amount);
    expect(forecast.wideError).toBeGreaterThan(forecast.typicalError);
    expect(spread[29]).toBeCloseTo(forecast.wideError);
    expect(spread[6]).toBeCloseTo(forecast.wideError * Math.sqrt(7 / 30));
    expect(spread.every((value, i) => i === 0 || value >= spread[i - 1] - 1e-9)).toBe(true);
    expect(forecast.days.every((day) => day.low >= 0 && day.low <= day.amount)).toBe(true);
  });

  it("does not go below zero when the audience shrinks fast", () => {
    const forecast = growthForecast(series(200, (day) => (day < 175 ? 100 : 275 - day)))!;
    expect(forecast.now).toBe(76);
    expect(Math.min(...forecast.days.map((day) => day.low))).toBeGreaterThanOrEqual(0);
  });

  it("counts calendar days when a snapshot is missing", () => {
    const points = series(200, (day) => 100 + day).filter((_, day) => day !== 180);
    expect(growthForecast(points)).toMatchObject({ now: 299, before: 269 });
  });

  it("needs recorded counts for the trend and enough real backtests", () => {
    const points = series(200, (day) => 100 + day);
    expect(growthForecast(points.filter((_, day) => day !== 169))).toBeNull();
    expect(growthForecast([points[0], points[169], points[199]])).toBeNull();
  });

  it("covers at least 90 percent of the errors even with just eight checks", () => {
    const forecast = growthForecast(series(110, (day) => (day === 109 ? 150 : 100)));
    expect(forecast).toMatchObject({ typicalError: 0, wideError: 0.5 });
  });

  it("stays silent with little history or few people", () => {
    expect(growthForecast([])).toBeNull();
    expect(growthForecast(series(100, (day) => 100 + day))).toBeNull();
    expect(growthForecast(series(300, () => 9))).toBeNull();
  });
});
