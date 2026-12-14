import { beforeEach, describe, expect, it } from "vitest";

import { DEV_MOCK } from "./devMock.js";
import { applyDemoDataset, applyPreviewMock } from "./scenarios.js";
import { relocalizeCheckoutDemo } from "./checkoutLayoutDemo.js";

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
