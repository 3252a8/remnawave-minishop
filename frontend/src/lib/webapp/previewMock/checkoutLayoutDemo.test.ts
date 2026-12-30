import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DEV_MOCK } from "./devMock.js";
import { applyDemoDataset, applyPreviewMock } from "./scenarios.js";
import { relocalizeCheckoutDemo } from "./checkoutLayoutDemo.js";
import { applyCheckoutCases } from "./checkoutCases.js";

describe("checkout renewal dates", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2040-01-01T10:00:00Z"));
    applyDemoDataset();
    DEV_MOCK.config.language = "en";
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("uses the same active term for tariff changes and each device renewal period", () => {
    applyPreviewMock("checkout-tariffs-renewal");
    applyCheckoutCases("hwid-renewal");
    expect(DEV_MOCK.data.subscription).toMatchObject({
      end_date: "2040-01-19T10:00:00.000Z",
      end_date_text: "19.01.2040",
      days_left: 18,
      remaining_text: "18 days",
      extra_hwid_devices_valid_until_text: "19.01.2040",
    });
    expect(DEV_MOCK.data.tariff_change_options).toMatchObject({
      current: { expires_at: "19.01.2040" },
    });
    const standard = DEV_MOCK.data.plans.filter((plan) => plan.tariff_key === "standard");
    for (const [months, until] of [
      [1, "18.02.2040"],
      [3, "18.04.2040"],
      [12, "18.01.2041"],
    ]) {
      expect(standard.find((plan) => plan.months === months)?.hwid_renewal).toMatchObject({
        valid_from_text: "19.01.2040",
        valid_until_text: until,
      });
    }
  });

  it("replaces the inactive subscription for a single-tariff renewal", () => {
    applyPreviewMock("checkout-tariffs-one");
    applyCheckoutCases("hwid-renewal,renewing");
    expect(DEV_MOCK.data.subscription).toMatchObject({
      active: true,
      end_date: "2040-01-19T10:00:00.000Z",
      end_date_text: "19.01.2040",
      days_left: 18,
    });
  });
});

describe("checkout tariffs demo language", () => {
  beforeEach(() => {
    applyDemoDataset();
  });

  it("words the demo tariffs in the demo user's language", () => {
    DEV_MOCK.config.language = "en";
    applyPreviewMock("checkout-tariffs-renewal");
    const names = new Set(DEV_MOCK.data.plans.map((plan) => plan.tariff_name));
    expect([...names]).toEqual(["Trial", "Basic", "Standard", "Premium"]);
    expect(DEV_MOCK.data.subscription.tariff_name).toBe("Standard");
    expect(DEV_MOCK.data.payment_methods.map((method) => method.name)).toContain("SBP");
  });

  it("re-words them after a language switch and keeps the rest", () => {
    DEV_MOCK.config.language = "en";
    applyPreviewMock("checkout-tariffs-renewal");
    DEV_MOCK.data.plans[1] = { ...DEV_MOCK.data.plans[1], price: 1 };
    relocalizeCheckoutDemo("ru");
    expect(DEV_MOCK.data.plans[1]).toMatchObject({ tariff_name: "Базовый", price: 1 });
    expect(DEV_MOCK.data.plans[1].subtitle).toBe("1 месяц");
    expect(DEV_MOCK.data.subscription.tariff_name).toBe("Стандарт");
    const options = DEV_MOCK.data.tariff_change_options as { current: { title: string } };
    expect(options.current.title).toBe("Стандарт");
  });
});
