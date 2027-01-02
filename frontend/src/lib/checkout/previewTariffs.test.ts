import { describe, expect, it } from "vitest";
import {
  previewCheckoutPlans,
  previewDefaultTariff,
  previewDevicePackages,
  previewTariffChangeOptions,
  previewTariffName,
  type CheckoutPreviewTariffs,
  type ShopTariff,
} from "./previewTariffs.js";

function tariff(patch: Partial<ShopTariff> & { key: string }): ShopTariff {
  return {
    access_code: null,
    appearance: null,
    billing_model: "period",
    conversion_rate_per_gb: null,
    conversion_rate_rub_per_gb: null,
    day_conversion_from_cheaper: null,
    day_conversion_from_dearer: null,
    enabled: true,
    external_squad_uuid: null,
    family_members: 0,
    family_member_devices: null,
    flexible_traffic_limit: null,
    hwid_device_limit: null,
    hwid_device_packages: null,
    monthly_gb: null,
    period_unit: "day",
    premium_flexible_traffic_limit: null,
    premium_monthly_gb: null,
    premium_topup_always_available: false,
    premium_topup_packages: null,
    premium_traffic_limit_strategy: null,
    premium_unlimited: false,
    topup_always_available: false,
    topup_packages: null,
    traffic_limit_strategy: null,
    traffic_packages: null,
    tribute: null,
    ...patch,
  };
}

// As the admin tariffs store holds them: periods in days.
const source: CheckoutPreviewTariffs = {
  currency: "rub",
  defaultTariff: "plus",
  tariffs: [
    tariff({
      key: "standard",
      names: { ru: "Стандарт", en: "Standard" },
      descriptions: { ru: "Базовые локации", en: "Base locations" },
      monthly_gb: 150,
      hwid_device_limit: 5,
      enabled_periods: [30, 365],
      prices_rub: { "30": 190, "365": 1790 },
      prices_stars: { "30": 120 },
    }),
    tariff({
      key: "plus",
      names: { ru: "Plus", en: "Plus" },
      monthly_gb: 300,
      hwid_device_limit: 7,
      premium_monthly_gb: 50,
      enabled_periods: [90, 30],
      prices: { rub: { "30": 390, "90": 1090 } },
      hwid_device_packages: {
        rub: [
          { count: 3, price: 290, traffic_bonus_gb: 45, min_price: null, period_unit: "month" },
          { count: 1, price: 120, traffic_bonus_gb: 0, min_price: null, period_unit: "month" },
        ],
      },
    }),
    tariff({ key: "off", enabled: false, enabled_periods: [30], prices_rub: { "30": 10 } }),
    tariff({ key: "traffic", billing_model: "traffic", traffic_packages: null }),
    tariff({ key: "unpriced", enabled_periods: [30] }),
  ],
};

describe("preview tariffs from the shop's catalog", () => {
  it("turns enabled, priced period tariffs into plans in the preview language", () => {
    const plans = previewCheckoutPlans(source, "en");
    expect([...new Set(plans.map((plan) => plan.tariff_key))]).toEqual(["standard", "plus"]);
    const year = plans.find((plan) => plan.id === "standard:period:365d")!;
    expect(year).toMatchObject({
      tariff_name: "Standard",
      description: "Base locations",
      duration_days: 365,
      months: 12,
      price: 1790,
      currency: "RUB",
      monthly_gb: 150,
      effective_hwid_device_limit: 5,
      premium_enabled: false,
      is_default_tariff: false,
    });
    expect(plans.find((plan) => plan.id === "standard:period:30d")?.stars_price).toBe(120);
    const plus = plans.filter((plan) => plan.tariff_key === "plus");
    // Shortest first, prices of the catalog currency, premium traffic kept.
    expect(plus.map((plan) => [plan.months, plan.price])).toEqual([
      [1, 390],
      [3, 1090],
    ]);
    expect(plus[0]).toMatchObject({ premium_enabled: true, premium_monthly_gb: 50 });
    expect(plus[0].is_default_tariff).toBe(true);
    expect(previewCheckoutPlans(source, "ru")[0].tariff_name).toBe("Стандарт");
  });

  it("reads month-based catalogs and falls back to the key for a missing name", () => {
    const months: CheckoutPreviewTariffs = {
      currency: "RUB",
      tariffs: [
        tariff({
          key: "solo",
          period_unit: "month",
          enabled_periods: [1, 12],
          prices_rub: { "1": 99, "12": 990 },
        }),
      ],
    };
    const plans = previewCheckoutPlans(months, "de");
    expect(plans.map((plan) => [plan.duration_days, plan.months, plan.tariff_name])).toEqual([
      [30, 1, "solo"],
      [365, 12, "solo"],
    ]);
    expect(previewDefaultTariff(months)).toBe("solo");
  });

  it("gives nothing for an empty or missing catalog, so the demo takes over", () => {
    expect(previewCheckoutPlans(null)).toEqual([]);
    expect(previewCheckoutPlans({ currency: "rub", tariffs: [] })).toEqual([]);
    expect(previewDefaultTariff(undefined)).toBe("");
    expect(previewTariffChangeOptions(null)).toBeNull();
  });

  it("starts from the default tariff, or the first one sold", () => {
    expect(previewDefaultTariff(source)).toBe("plus");
    expect(previewDefaultTariff({ ...source, defaultTariff: "off" })).toBe("standard");
  });

  it("changes from the default tariff to every other one", () => {
    const options = previewTariffChangeOptions({ ...source, defaultTariff: "standard" }, "en")!;
    expect(options.current).toMatchObject({ tariff_key: "standard", title: "Standard" });
    expect(options.targets.map((target) => target.tariff_key)).toEqual(["plus"]);
    const [target] = options.targets;
    expect(target).toMatchObject({ title: "Plus", monthly_gb: 300, premium_enabled: true });
    // A dearer tariff offers to pay the difference or to recalculate the days.
    expect(target.actions.map((action) => action.mode)).toEqual(["paid_diff", "recalc_days"]);
    expect(target.actions[0]).toMatchObject({ kind: "payment", currency: "RUB" });
    expect(Number(target.actions[0].price)).toBeGreaterThan(0);
    // A cheaper one only recalculates.
    const down = previewTariffChangeOptions(source, "en")!;
    expect(down.targets[0].actions.map((action) => action.mode)).toEqual(["recalc_days"]);
    expect(previewTariffChangeOptions({ ...source, tariffs: [source.tariffs[0]] })).toBeNull();
  });

  it("offers the tariff's own device packages and its name", () => {
    expect(previewDevicePackages(source, "plus")).toEqual([
      { count: 1, price: 120, bonus: 0 },
      { count: 3, price: 290, bonus: 45 },
    ]);
    expect(previewDevicePackages(source, "standard")).toEqual([]);
    expect(previewDevicePackages(source, "off")).toEqual([]);
    expect(previewTariffName(source, "plus", "en")).toBe("Plus");
    expect(previewTariffName(source, "off", "en")).toBe("");
  });
});
