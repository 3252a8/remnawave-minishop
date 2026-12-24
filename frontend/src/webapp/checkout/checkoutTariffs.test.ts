import { describe, expect, it } from "vitest";
import { demoCheckoutAppearance, demoCheckoutPlans } from "$lib/checkout/demoData.js";
import { buildTariffCatalog } from "$lib/webapp/tariffs.js";
import type { PlanView, TariffChangeAction } from "$lib/webapp/types.js";
import {
  accentInk,
  accentTone,
  buildTariffOptions,
  periodShortLabel,
  plansOfTariff,
  priceMethod,
  tariffFactLine,
  tariffFigure,
  withChosenLimits,
  visibleAccent,
} from "./checkoutTariffs.js";
import { checkoutPaymentPart } from "../payment-dialogs/checkoutDialogText.js";
import { tariffChangeActionTitle } from "../payment-dialogs/tariffChangeActionTitle.js";
import { checkoutBarDetail, checkoutLayoutSubtitle } from "./checkoutWindowText.js";

const t = (key: string, params: Record<string, unknown> = {}) =>
  `${key}${Object.keys(params).length ? JSON.stringify(params) : ""}`;

describe("the colour of a tariff", () => {
  it("is the owner's unless the window would hide it", () => {
    for (const tone of ["light", "dark"] as const) {
      expect(visibleAccent("#19e68c", tone)).toBe("#19e68c");
      expect(visibleAccent("", tone)).toBe("");
    }
    expect(visibleAccent("#111111", "light")).toBe("#111111");
    expect(visibleAccent("#111111", "dark")).not.toBe("#111111");
    expect(visibleAccent("#ffffff", "dark")).toBe("#ffffff");
    expect(visibleAccent("#ffffff", "light")).not.toBe("#ffffff");
  });
});

describe("tariff options", () => {
  const plans = demoCheckoutPlans(null, "en") as PlanView[];
  const options = buildTariffOptions(
    buildTariffCatalog(plans),
    plans,
    demoCheckoutAppearance("en"),
    t,
    "en"
  );

  it("takes the cheapest month for 'from' and the only price for one plan", () => {
    const standard = options.find((option) => option.key === "standard")!;
    // The same 30-day price the year shows under itself.
    expect(standard.fromPrice).toBe('wa_co_from_price{"price":"147 ₽"}');
    expect(standard.fromSuffix).toBe("wa_co_per_month");
    const trial = options.find((option) => option.key === "trial")!;
    expect(trial.fromPrice).toBe("49 ₽");
    expect(trial.plansCount).toBe(1);
  });

  it("carries the template appearance", () => {
    const standard = options.find((option) => option.key === "standard")!;
    expect(standard.accent).toBe("#19e68c");
    expect(standard.label).toBe("Popular");
    expect(standard.corner).toBe("S");
    expect(standard.image).toMatch(/^data:image\/svg\+xml/);
  });

  function card(own: PlanView[], method = "") {
    const named = own.map((plan) => ({ tariff_key: "x", currency: "RUB", ...plan }));
    const catalog = buildTariffCatalog(named);
    const [option] = buildTariffOptions(catalog, named, {}, t, "en", method);
    return `${option.fromPrice} ${option.fromSuffix}`.trim();
  }

  it("prices traffic packages per gigabyte", () => {
    expect(
      card([
        { id: "a", sale_mode: "traffic_package", months: 50, traffic_gb: 50, price: 250 },
        { id: "b", sale_mode: "traffic_package", months: 200, traffic_gb: 200, price: 380 },
      ])
    ).toMatch(/^wa_co_from_price\{"price":"1[.,]90? ₽"\} wa_co_per_gb$/);
  });

  it("names Stars-only plans in Stars and never as zero roubles", () => {
    expect(card([{ id: "a", months: 1, price: 0, stars_price: 99, subtitle: "1 month" }])).toBe(
      "99 ⭐ 1 month"
    );
    const both = [
      { id: "a", months: 1, duration_days: 30, price: 0, stars_price: 100 },
      { id: "b", months: 3, duration_days: 90, price: 0, stars_price: 240 },
    ];
    expect(card(both)).toBe('wa_co_from_price{"price":"80 ⭐"} wa_co_per_month');
    // Next to a money price the Stars-only plan does not make the card cheaper.
    expect(card([{ id: "c", months: 1, duration_days: 30, price: 290 }, both[1]])).toBe(
      'wa_co_from_price{"price":"290 ₽"} wa_co_per_month'
    );
  });

  it("writes a Stars-only price in Stars whatever method is chosen", () => {
    expect(priceMethod({ price: 0, stars_price: 99 }, "cloudpayments")).toBe("stars");
    expect(priceMethod({ price: 190, stars_price: 99 }, "cloudpayments")).toBe("cloudpayments");
    expect(priceMethod({ price: 0 }, "cloudpayments")).toBe("cloudpayments");
    expect(priceMethod({ price: 0, stars_price: 99 }, "telegram_stars")).toBe("telegram_stars");
  });

  it("follows the payment method and names the cheapest short period", () => {
    const plans = [
      { id: "a", duration_days: 30, price: 290, stars_price: 150 },
      { id: "b", duration_days: 90, price: 780, stars_price: 390 },
    ];
    expect(card(plans)).toBe('wa_co_from_price{"price":"260 ₽"} wa_co_per_month');
    expect(card(plans, "stars")).toBe('wa_co_from_price{"price":"130 ⭐"} wa_co_per_month');
    expect(
      card([
        { id: "a", duration_days: 7, price: 70, subtitle: "7 days" },
        { id: "b", duration_days: 14, price: 120, subtitle: "14 days" },
      ])
    ).toBe('wa_co_from_price{"price":"70 ₽"} 7 days');
  });

  it("filters plans by tariff", () => {
    expect(plansOfTariff(plans, "premium")).toHaveLength(4);
    expect(plansOfTariff(plans, "missing")).toEqual([]);
  });
});

describe("limits on a card", () => {
  const limits = (own: PlanView) => {
    const plans = [{ tariff_key: "x", months: 1, price: 100, currency: "RUB", ...own }];
    return buildTariffOptions(buildTariffCatalog(plans), plans, {}, t, "en");
  };

  it("grow with the chosen add-ons of that tariff only", () => {
    const options = limits({ monthly_gb: 150, effective_hwid_device_limit: 3 });
    const chosen = options[0].facts.map((fact) =>
      fact.kind === "devices" ? { ...fact, units: 5 } : fact
    );
    const [grown] = withChosenLimits(options, "x", chosen);
    expect(grown.facts.map((fact) => [fact.kind, fact.units, Boolean(fact.grown)])).toEqual([
      ["devices", 5, true],
      ["traffic", 150, false],
    ]);
    expect(withChosenLimits(options, "other", chosen)[0]).toBe(options[0]);
    expect(withChosenLimits(options, "x", [])[0]).toBe(options[0]);
  });

  it("get the name of an add-on the tariff does not include at all", () => {
    const own = {
      monthly_gb: 150,
      effective_hwid_device_limit: 3,
      premium_enabled: true,
      premium_monthly_gb: 0,
      premium_title: "LTE",
    };
    const options = limits(own);
    expect(options[0].facts.map((fact) => fact.kind)).toEqual(["devices", "traffic"]);
    const premium = {
      kind: "premium_traffic" as const,
      label: "LTE",
      known: true,
      unlimited: false,
      unavailable: false,
      units: 50,
    };
    const [named] = withChosenLimits(options, "x", [...options[0].facts, premium]);
    expect(named.facts.at(-1)).toMatchObject({ kind: "premium_traffic", units: 50, grown: true });
    expect(tariffFactLine(named.facts.at(-1)!, t, "en")).toBe("LTE: 50\u00a0GB");
    // Nothing chosen, nothing to name.
    for (const none of [
      { ...premium, units: 0 },
      { ...premium, unavailable: true },
    ]) {
      expect(withChosenLimits(options, "x", [none])[0].facts).toHaveLength(2);
    }
  });

  it("are big numbers with words, and an endless one is never a zero", () => {
    const [option] = limits({
      monthly_gb: 1.5,
      effective_hwid_device_limit: 1,
      traffic_limit_strategy: "MONTH",
    });
    const [devices, traffic] = option.facts;
    expect(tariffFigure(devices, t, "en")).toMatchObject({
      value: "1",
      words: "wa_co_devices_word_one",
    });
    expect(tariffFigure(traffic, t, "en")).toMatchObject({
      value: "1.5",
      words: 'wa_co_per_month_value{"value":"GB"}',
    });
    expect(tariffFactLine(traffic, t, "en")).toBe('wa_co_per_month_value{"value":"1.5 GB"}');

    const endless = limits({ monthly_gb: 0, effective_hwid_device_limit: 0 })[0].facts;
    expect(endless.map((fact) => tariffFigure(fact, t, "en"))).toEqual([
      { value: "∞", units: null, words: "wa_co_devices_unlimited" },
      { value: "∞", units: null, words: "wa_co_traffic_unlimited" },
    ]);
    // Add-ons cannot grow what has no limit.
    const more = endless.map((fact) => ({ ...fact, unlimited: false, units: 5 }));
    const [same] = withChosenLimits([{ ...option, facts: endless }], "x", more);
    expect(same.facts.every((fact) => fact.unlimited && !fact.grown)).toBe(true);
  });

  it("name premium traffic in a line of limits", () => {
    const [option] = limits({
      monthly_gb: 150,
      premium_enabled: true,
      premium_monthly_gb: 50,
      premium_title: "LTE",
      traffic_limit_strategy: "MONTH",
    });
    const premium = option.facts.find((fact) => fact.kind === "premium_traffic")!;
    expect(tariffFactLine(premium, t, "en")).toMatch(/LTE.*: 50\sGB$/);
  });
});

describe("the summary bar", () => {
  it("says how long the purchase lasts", () => {
    const month = { months: 1, price: 190 };
    expect(checkoutBarDetail(month, false, "11.01.2027", t)).toBe(
      'wa_co_until{"date":"11.01.2027"}'
    );
    expect(checkoutBarDetail(month, true, "", t)).toBe("wa_co_from_activation");
    expect(checkoutBarDetail({ months: 1, price: 0 }, false, "", t)).toBe(
      'wa_co_free_subtitle{"days":30}'
    );
    const packages = { sale_mode: "traffic_package", months: 50, traffic_gb: 50, price: 250 };
    expect(checkoutBarDetail(packages, false, "", t)).toBe("");
  });
});

describe("period labels", () => {
  it("names traffic packages in gigabytes", () => {
    expect(
      periodShortLabel({ sale_mode: "traffic_package", months: 12, traffic_gb: 12 }, t)
    ).toMatch(/^12/);
    expect(
      checkoutLayoutSubtitle({ months: 1, price: 0, stars_price: 99 }, false, "Pick a term", t)
    ).toBe("Pick a term");
    expect(checkoutLayoutSubtitle({ months: 1, price: 0 }, false, "Pick a term", t)).toBe(
      'wa_co_free_subtitle{"days":30}'
    );
  });

  it("shortens months, years and days", () => {
    expect(periodShortLabel({ months: 3 }, t)).toBe('wa_co_months_short{"count":3}');
    expect(periodShortLabel({ months: 12 }, t)).toBe('wa_co_years_one{"count":1}');
    expect(periodShortLabel({ months: 24 }, t)).toBe('wa_co_years_few{"count":2}');
    expect(periodShortLabel({ duration_days: 7 }, t)).toBe('wa_co_days_short{"count":7}');
    expect(periodShortLabel({ duration_days: 90 }, t)).toBe('wa_co_months_short{"count":3}');
  });
});

describe("payment parts", () => {
  it("maps template blocks onto the payment controls", () => {
    expect(checkoutPaymentPart(null)).toBe("all");
    expect(checkoutPaymentPart({ type: "methods" })).toBe("methods");
    expect(checkoutPaymentPart({ type: "summary" })).toBe("summary");
  });

  it("titles tariff change options as before", () => {
    expect(tariffChangeActionTitle({ mode: "paid_diff" } as TariffChangeAction, "114 ₽", t)).toBe(
      'wa_tariff_change_pay_diff{"price":"114 ₽"}'
    );
    expect(
      tariffChangeActionTitle({ mode: "recalc_days", days_after: 9 } as TariffChangeAction, "", t)
    ).toBe('wa_tariff_change_recalc_days{"days":9}');
  });
});

describe("accentInk", () => {
  it("writes dark on light accents and white on dark ones", () => {
    expect(accentInk("#19e68c")).toBe("#03100a");
    expect(accentInk("#ffd54a")).toBe("#03100a");
    expect(accentInk("#000080")).toBe("#ffffff");
    expect(accentInk("#5b3fd6")).toBe("#ffffff");
    expect(accentInk("green")).toBe("");
  });

  it("knows the accents that can be text themselves", () => {
    expect(["#19e68c", "#5ab0ff", "#b18cff"].map(accentTone)).toEqual(["light", "light", "light"]);
    expect(accentTone("#2b1a78")).toBe("dark");
    expect(accentTone("#8a6a3a")).toBeUndefined();
    expect(accentTone("green")).toBeUndefined();
  });
});
