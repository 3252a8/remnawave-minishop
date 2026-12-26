import { describe, expect, it, vi } from "vitest";

import { makeBillingStore } from "./billingStoreTestSupport.js";

describe("billingStore: new-customers-only promo rejection", () => {
  it("shows the localized message when quotePromo rejects an existing customer", async () => {
    const { store } = makeBillingStore({
      billing: {
        quotePromo: vi.fn().mockResolvedValue({
          ok: true,
          valid: false,
          reason: "Server fallback text",
          reason_key: "promo_code_new_customers_only",
        }),
      },
    });
    store.update((state) => ({
      ...state,
      paymentModalOpen: true,
      selectedPlan: { id: "standard:period:30", sale_mode: "subscription", months: 1, price: 290 },
      selectedMethod: "card",
    }));
    store.setCheckoutPromoInput("WELCOME20");
    await store.applyCheckoutPromo();
    expect(store).toMatchObject({
      checkoutPromoAppliedCode: "",
      checkoutPromoIsError: true,
      checkoutPromoStatus: "wa_promo_new_customers_only",
    });
  });
});
