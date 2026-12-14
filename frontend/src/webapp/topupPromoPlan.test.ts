import { describe, expect, it } from "vitest";
import { checkoutLayoutSubtitle } from "./checkout/checkoutWindowText.js";
import { discountedCheckoutPlan, planSaleModeBase } from "./topupPromoPlan.js";

const t = (key: string, params: Record<string, unknown> = {}) =>
  `${key}${Object.keys(params).length ? JSON.stringify(params) : ""}`;

describe("top-up promo plans", () => {
  it("names the kind of sale", () => {
    expect(planSaleModeBase({ device_count: 2 })).toBe("hwid");
    expect(planSaleModeBase({ sale_mode: "premium_topup" })).toBe("traffic_topup");
    expect(planSaleModeBase({ sale_mode: "traffic_package" })).toBe("traffic");
    expect(planSaleModeBase(null)).toBe("subscription");
  });

  it("applies a percentage to money and stars", () => {
    expect(discountedCheckoutPlan({ price: 200, stars_price: 100 }, 25)).toEqual({
      price: 150,
      stars_price: 75,
    });
    const plan = { price: 200 };
    expect(discountedCheckoutPlan(plan, 0)).toBe(plan);
  });
});

describe("checkoutLayoutSubtitle", () => {
  it("explains a gift, names a free period and keeps the description otherwise", () => {
    expect(checkoutLayoutSubtitle({ price: 190 }, true, "desc", t)).toBe(
      "wa_gift_purchase_description"
    );
    expect(checkoutLayoutSubtitle({ price: 0, duration_days: 7 }, false, "desc", t)).toBe(
      'wa_co_free_subtitle{"days":7}'
    );
    expect(checkoutLayoutSubtitle({ price: 190 }, false, "desc", t)).toBe("desc");
  });
});
