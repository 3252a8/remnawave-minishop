import { describe, expect, it } from "vitest";
import { paymentMethodDisabledReason } from "./paymentMethodReason.js";
import { TELEGRAM_STARS_MINI_APP_REQUIRED } from "./tariffs.js";

const t = (key: string, params: Record<string, unknown> = {}) =>
  `${key}${params.amount ? `:${params.amount}` : ""}`;

describe("paymentMethodDisabledReason", () => {
  it("explains a locked method the same way in every view", () => {
    expect(paymentMethodDisabledReason({ id: "a", min_amount: 500 }, t)).toBe("");
    expect(
      paymentMethodDisabledReason(
        { id: "a", disabled: true, min_amount: 500, min_currency: "RUB" },
        t
      )
    ).toBe("wa_payment_method_minimum:500 ₽");
    expect(
      paymentMethodDisabledReason(
        { id: "stars", disabled: true, disabled_reason: TELEGRAM_STARS_MINI_APP_REQUIRED },
        t
      )
    ).toBe("wa_payment_stars_telegram_required");
    expect(
      paymentMethodDisabledReason({ id: "a", disabled: true, disabled_message: "Later" }, t)
    ).toBe("Later");
    expect(paymentMethodDisabledReason({ id: "a", disabled: true }, t)).toBe("");
  });
});
