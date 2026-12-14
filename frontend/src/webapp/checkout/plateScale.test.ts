import { describe, expect, it } from "vitest";
import type { CheckoutTariffFact, CheckoutTariffOption } from "./checkoutTariffs.js";
import { levelColor, placesScale, tariffScale } from "./plateScale.js";

type Limit = number | "unlimited" | null;

function tariff(key: string, limit: Limit, period: CheckoutTariffFact["period"] = "month") {
  const facts = [
    ...(limit === null
      ? []
      : [
          {
            kind: "traffic",
            units: limit === "unlimited" ? 0 : limit,
            unlimited: limit === "unlimited",
            period,
          },
        ]),
  ];
  return { key, title: key, facts } as unknown as CheckoutTariffOption;
}
const states = (tariffs: CheckoutTariffOption[], key: string) =>
  tariffScale(tariffs, key)?.bars.map((bar) => bar.state);

describe("the bars of tariffs", () => {
  const four = [tariff("a", 25), tariff("b", 50), tariff("c", 150), tariff("d", 500)];

  it("fill up to the chosen tariff, from red to green", () => {
    expect(states(four, "a")).toEqual(["on", "off", "off", "off"]);
    expect(states(four, "c")).toEqual(["on", "on", "on", "off"]);
    expect(tariffScale(four, "a")?.color).toBe(levelColor(0));
    expect(tariffScale(four, "d")?.color).toBe(levelColor(1));
    const heights = tariffScale(four, "a")!.bars.map((bar) => bar.height);
    expect([...heights].sort((a, b) => a - b)).toEqual(heights);
    expect(heights[0]).toBeGreaterThan(0.24);
    expect(heights[3]).toBe(1);
  });

  it("stand by size, whatever the order of the store", () => {
    const mixed = [four[3], four[0], four[2], four[1]];
    expect(states(mixed, "b")).toEqual(["on", "on", "off", "off"]);
  });

  it("give unlimited the whole height, and the others less", () => {
    const heights = tariffScale([tariff("a", 100), tariff("b", "unlimited")], "a")!.bars.map(
      (bar) => bar.height
    );
    expect(heights[1]).toBe(1);
    expect(heights[0]).toBeLessThan(0.9);
    // Unlimited has no period to differ in.
    expect(states([tariff("a", 5, "day"), tariff("b", "unlimited", "month")], "b")).toEqual([
      "on",
      "on",
    ]);
  });

  it("are left out when they would say nothing or a lie", () => {
    expect(tariffScale([tariff("a", 100)], "a")).toBeNull();
    expect(tariffScale([tariff("a", 100), tariff("b", 100)], "a")).toBeNull();
    expect(tariffScale([tariff("a", 100), tariff("b", null)], "a")).toBeNull();
    expect(tariffScale([tariff("a", 5, "day"), tariff("b", 100, "month")], "a")).toBeNull();
    expect(tariffScale(four, "gone")).toBeNull();
    const many = Array.from({ length: 9 }, (_, index) => tariff(`t${index}`, index + 1));
    expect(tariffScale(many, "t0")).toBeNull();
  });

  it("show tariffs with one limit at one level", () => {
    const twins = [tariff("a", 50), tariff("b", 50), tariff("c", 100)];
    expect(states(twins, "a")).toEqual(["on", "on", "off"]);
    expect(tariffScale(twins, "a")?.color).toBe(tariffScale(twins, "b")?.color);
  });
});

describe("the bars of devices", () => {
  it("keep what was there apart from what is added", () => {
    expect(placesScale(6, 7)?.bars.map((bar) => bar.state)).toEqual([
      ...Array(6).fill("had"),
      "on",
    ]);
  });

  it("are left out for sums that bars cannot count", () => {
    expect(placesScale(3, 3)).toBeNull();
    expect(placesScale(20, 21)).toBeNull();
    expect(placesScale(1.5, 3)).toBeNull();
  });
});

it("names a colour for every level", () => {
  expect([0, 0.25, 0.5, 0.75, 1].map(levelColor)).toEqual([
    "#ff5460",
    "#ff923c",
    "#fad038",
    "#a6e048",
    "#2ed68c",
  ]);
  expect(levelColor(7)).toBe("#2ed68c");
});
