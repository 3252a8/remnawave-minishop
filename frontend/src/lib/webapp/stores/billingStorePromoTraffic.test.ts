import { describe, expect, it, vi } from "vitest";

import { makeBillingStore } from "./billingStoreTestSupport.js";

const quote = (traffic_multiplier?: number | null) => ({
  ok: true,
  valid: true,
  code: "MORE",
  discount_percent: 0,
  applies_to: "topup",
  effective_amount: 340,
  traffic_multiplier,
});

async function applied(traffic_multiplier?: number | null) {
  const { store } = makeBillingStore({
    billing: { quotePromo: vi.fn().mockResolvedValue(quote(traffic_multiplier)) },
  });
  store.update((state) => ({
    ...state,
    topupModalOpen: true,
    selectedTopupPlan: { id: "standard:topup:50", sale_mode: "topup", traffic_gb: 50, price: 340 },
    selectedMethod: "card",
  }));
  store.setCheckoutPromoInput("MORE");
  await store.applyCheckoutPromo();
  return store;
}

describe("billingStore: a code that multiplies traffic", () => {
  it("keeps the multiplier next to the price, which stays the same", async () => {
    const store = await applied(1.5);
    expect(store).toMatchObject({
      checkoutPromoAppliedCode: "MORE",
      checkoutPromoDiscountPercent: 0,
      checkoutPromoTrafficMultiplier: 1.5,
    });
  });

  it("is 1 without one, after clearing and while another code is typed", async () => {
    expect((await applied()).checkoutPromoTrafficMultiplier).toBe(1);
    expect((await applied(null)).checkoutPromoTrafficMultiplier).toBe(1);

    const cleared = await applied(2);
    cleared.clearCheckoutPromo();
    expect(cleared.checkoutPromoTrafficMultiplier).toBe(1);

    const retyped = await applied(2);
    retyped.setCheckoutPromoInput("MOR");
    expect(retyped.checkoutPromoTrafficMultiplier).toBe(1);
  });
});
