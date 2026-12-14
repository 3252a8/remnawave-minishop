import { describe, expect, it } from "vitest";
import { tariffLimitFacts, type BillingPlan } from "$lib/webapp/tariffs.js";
import type { TariffChangeAction } from "$lib/webapp/types.js";
import { limitChange, limitKinds } from "./limitChange.js";
import { tariffChangeTile } from "./tariffChangeText.js";

const t = (key: string, params?: Record<string, unknown>) =>
  params && Object.keys(params).length ? `${key}${JSON.stringify(params)}` : key;

const tile = (action: Partial<TariffChangeAction>, endDate = "30.12.2026", price = "114 ₽") =>
  tariffChangeTile(action as TariffChangeAction, { price, endDate, t, lang: "ru" });

describe("ways to change a tariff as tiles", () => {
  it("names the difference and the term it keeps", () => {
    expect(tile({ mode: "paid_diff", kind: "payment", title: "paid_diff" })).toEqual({
      label: "wa_co_change_paid",
      value: "114 ₽",
      hint: 'wa_co_change_until{"date":"30.12.2026"}',
    });
    expect(tile({ mode: "paid_diff", kind: "payment" }, "").hint).toBe("wa_co_change_same_days");
    expect(tile({ mode: "paid_diff", kind: "payment" }, "", "71 ⭐").value).toBe("71 ⭐");
  });

  it("says whether the term gets shorter or longer", () => {
    const recalc = (days_after: number, remaining_days?: number) =>
      tile({ mode: "recalc_days", kind: "free", days_after, remaining_days });
    expect(recalc(9, 18)).toMatchObject({
      label: "wa_co_change_free",
      value: 'wa_co_days_many{"count":9}',
    });
    expect(recalc(9, 18).hint).toContain("wa_co_change_shorter");
    expect(recalc(28, 18).hint).toContain("wa_co_change_longer");
    expect(recalc(18, 18).hint).toBe("wa_co_change_same_days");
    expect(recalc(1).value).toBe('wa_co_days_one{"count":1}');
    expect(recalc(1).hint).toBe("");
  });

  it("gives gigabytes, packages and periods their own words", () => {
    const converted = { mode: "convert_days_to_gb", kind: "free", converted_gb: 40 };
    expect(tile({ ...converted, remaining_days: 18 })).toMatchObject({
      value: "40 GB",
      hint: 'wa_co_change_instead{"days":18}',
    });
    expect(tile(converted).hint).toBe("");
    expect(tile({ mode: "buy_package", kind: "payment", traffic_gb: 50 })).toMatchObject({
      label: "+50 GB",
      value: "114 ₽",
    });
    expect(tile({ mode: "buy_period", kind: "payment", title: "1 месяц" }).label).toBe("1 месяц");
    expect(tile({ mode: "buy_period", kind: "payment", duration_days: 90 }).label).toBe(
      'wa_co_months_short{"count":3}'
    );
  });

  it("never hides the price of an action it does not know", () => {
    expect(tile({ mode: "new_way", kind: "payment", title: "New way" })).toMatchObject({
      label: "New way",
      value: "114 ₽",
    });
    expect(tile({ mode: "new_way", kind: "free" }).value).toBe("new_way");
  });
});

describe("what changes with the tariff", () => {
  const facts = (plan: Partial<BillingPlan>) => tariffLimitFacts(plan as BillingPlan, { t });
  const base = {
    billing_model: "period",
    monthly_gb: 150,
    effective_hwid_device_limit: 3,
    premium_enabled: false,
    traffic_limit_strategy: "MONTH",
  };
  const change = (kind: "devices" | "traffic" | "premium_traffic", to: Partial<BillingPlan>) =>
    limitChange(kind, facts(base), facts({ ...base, ...to }));

  it("tells gains from losses and from no change", () => {
    expect(change("devices", { effective_hwid_device_limit: 5 }).tone).toBe("more");
    expect(change("devices", { effective_hwid_device_limit: 1 }).tone).toBe("less");
    expect(change("devices", {}).tone).toBe("same");
    expect(change("traffic", { monthly_gb: 0 })).toMatchObject({
      tone: "more",
      to: { state: "unlimited" },
    });
    expect(change("premium_traffic", { premium_enabled: true, premium_monthly_gb: 50 })).toEqual({
      kind: "premium_traffic",
      from: { state: "none", units: 0, text: "" },
      to: { state: "limited", units: 50, text: "" },
      tone: "more",
      label: expect.any(String),
    });
    expect(change("premium_traffic", {}).tone).toBe("same");
  });

  it("does not compare what cannot be compared", () => {
    // Nothing is told about devices: no zero and no loss.
    expect(change("devices", { effective_hwid_device_limit: null })).toMatchObject({
      tone: "unclear",
      to: { state: "unknown" },
    });
    const weekly = change("traffic", { monthly_gb: 100, traffic_limit_strategy: "WEEK" });
    expect(weekly).toMatchObject({ tone: "unclear", label: "" });
    const packages = change("traffic", {
      billing_model: "traffic",
      monthly_gb: null,
      traffic_limit_strategy: "NO_RESET",
      traffic_packages: [50, 500],
    });
    expect(packages).toMatchObject({ tone: "unclear", label: "", to: { state: "range" } });
    expect(packages.to.text).toContain("500");
  });

  it("keeps the same rows for every target", () => {
    const premium = { ...base, premium_enabled: true, premium_monthly_gb: 50 };
    expect(limitKinds([facts(base), facts(base)])).toEqual(["devices", "traffic"]);
    expect(limitKinds([facts(base), facts(base), facts(premium)])).toEqual([
      "devices",
      "traffic",
      "premium_traffic",
    ]);
  });
});
