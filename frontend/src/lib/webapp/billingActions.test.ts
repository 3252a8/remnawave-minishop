import { describe, expect, it, vi } from "vitest";

import {
  billingErrorMessage,
  createBillingActions,
  TrialCaptchaCancelled,
} from "./billingActions.js";

describe("paid trial verification", () => {
  it("does not create an invoice when verification is cancelled", async () => {
    const api = vi.fn();
    const ensureTrialCaptcha = vi.fn(async () => false);
    const actions = createBillingActions({ api, ensureTrialCaptcha });
    await expect(
      actions.postPayment(actions.planPaymentBody({ sale_mode: "trial" }, "card"))
    ).rejects.toThrow(TrialCaptchaCancelled);
    expect(api).not.toHaveBeenCalled();
  });

  it("checks paid trial proof immediately before invoicing and leaves other payments alone", async () => {
    const api = vi.fn().mockResolvedValue({ ok: true });
    const ensureTrialCaptcha = vi.fn(async () => true);
    const actions = createBillingActions({ api, ensureTrialCaptcha });
    await actions.postPayment(actions.planPaymentBody({ sale_mode: "subscription" }, "card"));
    expect(ensureTrialCaptcha).not.toHaveBeenCalled();
    await actions.postPayment(actions.planPaymentBody({ sale_mode: "trial" }, "card"));
    expect(ensureTrialCaptcha).toHaveBeenCalledOnce();
    expect(api).toHaveBeenCalledTimes(2);
  });
});

describe("billing error translation", () => {
  it("uses the tariff error code for both quote and payment failures", () => {
    const error = {
      error: "tariff_switch_required",
      message: "Switch the active tariff before purchasing its renewal",
    };
    const t = (key: string) => `translated:${key}`;
    expect(billingErrorMessage(error, t)).toBe("translated:wa_tariff_switch_required");
    expect(billingErrorMessage(error, t, "wa_checkout_quote_failed")).toBe(
      "translated:wa_tariff_switch_required"
    );
    expect(billingErrorMessage(null, t, "wa_checkout_quote_failed")).toBe(
      "translated:wa_checkout_quote_failed"
    );
  });

  it("explains a purchase that no longer matches the subscription in the customer's language", () => {
    const failure = {
      error: "entitlement_context_changed",
      message: "The active subscription no longer matches this purchase",
    };
    const t = (key: string) => `translated:${key}`;
    expect(billingErrorMessage(failure, t)).toBe("translated:wa_purchase_subscription_mismatch");
  });

  it("explains a suspended subscription for both quotes and payment creation", () => {
    const failure = { error: "subscription_suspended", message: "Subscription suspended" };
    const t = (key: string) => `translated:${key}`;
    for (const key of ["wa_checkout_quote_failed", "wa_payment_create_failed"]) {
      expect(billingErrorMessage(failure, t, key)).toBe("translated:wa_subscription_suspended");
    }
  });

  it("explains a new-customers-only code failure in the viewer language", () => {
    const failure = {
      error: "promo_code_new_customers_only",
      message: "New customers only",
    };
    const t = (key: string) => `translated:${key}`;
    for (const key of ["wa_checkout_quote_failed", "wa_payment_create_failed"]) {
      expect(billingErrorMessage(failure, t, key)).toBe("translated:wa_promo_new_customers_only");
    }
  });
});

describe("billing error transport failures", () => {
  const t = (key: string) => `translated:${key}`;

  it("says that the server could not be reached instead of transport or timeout text", () => {
    for (const failure of [
      new TypeError("Failed to fetch"),
      new TypeError("Load failed"),
      new Error("api_request_timeout"),
    ]) {
      expect(billingErrorMessage(failure, t)).toBe("translated:wa_network_error");
      expect(billingErrorMessage(failure, t, "wa_balance_topup_failed")).toBe(
        "translated:wa_network_error"
      );
    }
  });

  it("explains a server failure without a code with the translated failure", () => {
    const failure = Object.assign(new Error("service_unavailable"), { status: 503, payload: {} });
    expect(billingErrorMessage(failure, t)).toBe("translated:wa_payment_create_failed");
    expect(billingErrorMessage(failure, t, "wa_balance_topup_failed")).toBe(
      "translated:wa_balance_topup_failed"
    );
  });

  it("reads the code of a 5xx or 429 reply from the thrown error", () => {
    const failure = Object.assign(new Error("service_unavailable"), {
      status: 503,
      payload: { ok: false, error: "subscription_suspended", message: "Subscription suspended" },
    });
    expect(billingErrorMessage(failure, t)).toBe("translated:wa_subscription_suspended");
  });

  it("keeps the server reply text only for payment creation", () => {
    const reply = { ok: false, error: "balance_topup_above_maximum", message: "Too large" };
    expect(billingErrorMessage(reply, t)).toBe("Too large");
    expect(billingErrorMessage(reply, t, "wa_balance_topup_failed")).toBe(
      "translated:wa_balance_topup_failed"
    );
  });
});

describe("billingActions partner balance funding", () => {
  it.each(["topupPaymentBody", "deviceTopupPaymentBody"] as const)(
    "%s sends the day quote without mixing promo codes or money balances",
    (action) => {
      const actions = createBillingActions({ api: vi.fn() });
      const plan = {
        months: 2,
        traffic_gb: 50,
        device_count: 2,
        tariff_key: "pro",
        subscription_days: { eligible: true, quote_token: "signed-days-quote" },
      };
      const body = actions[action](plan, "subscription_days", "pro", "SALE", true, "partner");
      expect(body).toMatchObject({
        method: "subscription_days",
        tariff_key: "pro",
        quote_token: "signed-days-quote",
      });
      expect(body).not.toHaveProperty("promo_code");
      expect(body).not.toHaveProperty("balance_source");
      expect(body).not.toHaveProperty("use_partner_balance");
    }
  );
  it("keeps the recurring balance consent and flexible limits in subscription payments", () => {
    const actions = createBillingActions({ api: vi.fn() });
    const body = actions.planPaymentBody(
      { months: 3, tariff_key: "standard", sale_mode: "subscription" },
      "balance",
      {
        balanceSource: "partner",
        balanceAutoRenew: true,
        checkoutAddons: { device_count: 2, regular_limit_gb: 250, premium_limit_gb: 50 },
      }
    );
    expect(body).toMatchObject({
      method: "balance",
      balance_source: "partner",
      balance_auto_renew: true,
      checkout_addons: { device_count: 2, regular_limit_gb: 250, premium_limit_gb: 50 },
    });
    expect(actions.planPaymentBody({ months: 1 }, "card").balance_auto_renew).toBe(false);
    expect(actions.topupPaymentBody({ months: 1 }, "card")).not.toHaveProperty(
      "balance_auto_renew"
    );
    expect(actions.deviceTopupPaymentBody({ months: 1 }, "card")).not.toHaveProperty(
      "balance_auto_renew"
    );
  });
  it("includes the selection in every supported checkout payload", () => {
    const actions = createBillingActions({ api: vi.fn() });
    const plan = {
      months: 3,
      traffic_gb: 50,
      device_count: 2,
      tariff_key: "pro",
      sale_mode: "subscription@pro",
    };

    expect(
      actions.planPaymentBody(plan, "card", {
        usePartnerBalance: true,
      })
    ).toMatchObject({ balance_source: "partner", use_partner_balance: true });
    expect(actions.topupPaymentBody(plan, "card", "pro", null, true)).toMatchObject({
      balance_source: "partner",
      use_partner_balance: true,
    });
    expect(actions.deviceTopupPaymentBody(plan, "card", "pro", null, true)).toMatchObject({
      balance_source: "partner",
      use_partner_balance: true,
    });
    expect(
      actions.changePaymentBody(
        { mode: "buy_period", months: 3 },
        { tariff_key: "pro" },
        "card",
        true
      )
    ).toMatchObject({ balance_source: "partner", use_partner_balance: true });
  });

  it("sends the explicit main balance source through every checkout flow", () => {
    const actions = createBillingActions({ api: vi.fn() });
    const plan = {
      months: 3,
      traffic_gb: 50,
      device_count: 2,
      tariff_key: "pro",
      sale_mode: "subscription@pro",
    };

    expect(actions.planPaymentBody(plan, "card", { balanceSource: "user" })).toMatchObject({
      balance_source: "user",
      use_partner_balance: false,
    });
    expect(actions.topupPaymentBody(plan, "card", "pro", null, false, "user")).toMatchObject({
      balance_source: "user",
    });
    expect(actions.deviceTopupPaymentBody(plan, "card", "pro", null, false, "user")).toMatchObject({
      balance_source: "user",
    });
    expect(
      actions.changePaymentBody(
        { mode: "buy_period", months: 3 },
        { tariff_key: "pro" },
        "card",
        false,
        "user"
      )
    ).toMatchObject({ balance_source: "user" });
  });

  it("prefers a device checkout add-on over legacy device renewal", () => {
    const actions = createBillingActions({ api: vi.fn() });
    const plan = {
      months: 1,
      tariff_key: "pro",
      sale_mode: "subscription@pro",
    };

    expect(
      actions.planPaymentBody(plan, "card", {
        renewHwidDevices: true,
        checkoutAddons: {
          device_count: 2,
          regular_limit_gb: null,
          premium_limit_gb: null,
        },
      })
    ).toMatchObject({
      renew_hwid_devices: false,
      checkout_addons: { device_count: 2 },
    });
    expect(
      actions.planPaymentBody(plan, "card", {
        renewHwidDevices: true,
        checkoutAddons: {
          device_count: 0,
          regular_limit_gb: null,
          premium_limit_gb: null,
        },
      })
    ).toMatchObject({ renew_hwid_devices: true });
  });

  it("sends Wata subscription contacts only when checkout provides them", () => {
    const actions = createBillingActions({ api: vi.fn() });
    const plan = {
      months: 1,
      tariff_key: "pro",
      sale_mode: "subscription@pro",
    };

    expect(
      actions.planPaymentBody(plan, "wata_subscription", {
        payerEmail: "person@example.com",
        payerPhone: "+79991234567",
      })
    ).toMatchObject({
      payer_email: "person@example.com",
      payer_phone: "+79991234567",
    });
    expect(actions.planPaymentBody(plan, "card")).not.toHaveProperty("payer_email");
    expect(actions.planPaymentBody(plan, "card")).not.toHaveProperty("payer_phone");
  });
});
