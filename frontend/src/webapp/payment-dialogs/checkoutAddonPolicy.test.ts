import { describe, expect, it } from "vitest";
import { tariffLimitFacts } from "$lib/webapp/tariffs.js";
import type { PlanView } from "$lib/webapp/types.js";
import {
  addonsChargedFromStart,
  addonsDifferFromStart,
  initialAddonSelection,
  limitFactsWithSelection,
  methodRefusesAddons,
  offersAddonChoice,
  planWithAddons,
  type AddonDefinitions,
} from "./checkoutAddonPolicy.js";

// A renewal of a tariff with 50 GB of premium traffic whose customer has 100 GB:
// the server presets the current limit and prices it.
const definitions: AddonDefinitions = {
  premium_traffic: {
    kind: "premium_traffic",
    base_units: 50,
    max_total_units: 150,
    initial_units: 100,
    options: [
      { extra_units: 0, total_units: 50, price: 0 },
      { extra_units: 50, total_units: 100, price: 90, stars_price: 45 },
      { extra_units: 100, total_units: 150, price: 170, stars_price: 85 },
    ],
  },
};
const base = { device_count: 0, regular_limit_gb: null, premium_limit_gb: 50 };

describe("add-ons of a purchase", () => {
  it("knows that the window opens with a paid limit", () => {
    const initial = initialAddonSelection(definitions);
    expect(initial).toEqual({ device_count: 0, regular_limit_gb: null, premium_limit_gb: 100 });
    expect(addonsChargedFromStart(definitions, initial)).toBe(true);
    expect(addonsChargedFromStart(definitions, base)).toBe(false);
    expect(addonsChargedFromStart({}, initial)).toBe(false);
  });

  it("has a choice only when something can be added", () => {
    expect(offersAddonChoice(definitions, true)).toBe(true);
    // Premium traffic is all there is, and this customer does not see it.
    expect(offersAddonChoice(definitions, false)).toBe(false);
    expect(offersAddonChoice({}, true)).toBe(false);
    const premium = definitions.premium_traffic!;
    for (const options of [[], premium.options.slice(0, 1)]) {
      expect(offersAddonChoice({ premium_traffic: { ...premium, options } }, true)).toBe(false);
    }
  });

  it("adds the chosen limits to the price in both currencies", () => {
    const plan = { price: 300, stars_price: 150 } as PlanView;
    expect(planWithAddons(plan, definitions, initialAddonSelection(definitions))).toMatchObject({
      price: 390,
      stars_price: 195,
    });
    expect(planWithAddons(plan, definitions, base)).toMatchObject({ price: 300 });
  });

  it("notices a selection that differs from the opening one", () => {
    const initial = initialAddonSelection(definitions);
    expect(addonsDifferFromStart(definitions, base)).toBe(true);
    expect(addonsDifferFromStart(definitions, { ...initial, device_count: 1 })).toBe(true);
    expect(addonsDifferFromStart({}, base)).toBe(false);
  });

  it("feeds a limits block with the chosen amounts", () => {
    const t = (key: string) => key;
    const plan = { monthly_gb: 200, premium_monthly_gb: 50, checkout_addons: definitions };
    const facts = limitFactsWithSelection(
      tariffLimitFacts(plan, { t }),
      definitions,
      initialAddonSelection(definitions)
    );
    expect(facts.find((fact) => fact.kind === "premium_traffic")?.units).toBe(100);
    expect(facts.find((fact) => fact.kind === "traffic")?.units).toBe(200);
  });

  it("knows the methods that cannot sell add-ons", () => {
    const plan = { checkout_addons_unavailable_payment_method_ids: ["Tribute"] } as PlanView;
    expect(methodRefusesAddons(plan, "tribute")).toBe(true);
    expect(methodRefusesAddons(plan, "stars")).toBe(false);
    expect(methodRefusesAddons(null, "")).toBe(false);
  });
});
