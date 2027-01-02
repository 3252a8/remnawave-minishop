import { afterEach, describe, expect, it, vi } from "vitest";

import { createApiClient } from "../publicApi.js";
import { makeBillingStore } from "./billingStoreTestSupport.js";
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});
const translateFallback = (key: string, params: Record<string, unknown> = {}, fallback = "") =>
  String(fallback || key).replace(/\{(\w+)\}/g, (_, name) => String(params[name] ?? `{${name}}`));

describe("billingStore", () => {
  it.each([false, true])(
    "refreshes a stale day quote without retrying the purchase (devices=%s)",
    async (devices) => {
      const quote = {
        eligible: true,
        disabled_reason: null,
        days_to_charge: 4,
        current_expires_at: "2026-12-31T12:00:00Z",
        next_expires_at: "2026-12-27T12:00:00Z",
        minimum_remaining_days: 1,
        quote_token: "before",
      };
      const plan = { id: "topup", device_count: 1, traffic_gb: 25, subscription_days: quote };
      const refreshed = {
        ...plan,
        subscription_days: {
          ...quote,
          days_to_charge: 5,
          next_expires_at: "2026-12-26T12:00:00Z",
          quote_token: "after",
        },
      };
      const fetchOptions = vi
        .fn()
        .mockResolvedValue({ ok: true, plans: [refreshed], topup_kind: "regular" });
      const { store, billing, deps } = makeBillingStore({
        billing: {
          postPayment: vi
            .fn()
            .mockResolvedValue({ ok: false, error: "subscription_days_quote_stale" }),
          fetchTopupOptions: fetchOptions,
          fetchDeviceTopupOptions: fetchOptions,
        },
      });
      store.update((state) => ({
        ...state,
        selectedMethod: "card",
        topupKind: "regular",
        topupModalOpen: !devices,
        deviceTopupModalOpen: devices,
        selectedTopupPlan: plan,
        selectedDeviceTopupPlan: plan,
      }));
      await (devices ? store.createDeviceTopupPayment : store.createTopupPayment)({
        paymentMethod: "subscription_days",
      });
      expect(billing.postPayment).toHaveBeenCalledOnce();
      expect(fetchOptions).toHaveBeenCalledOnce();
      expect(devices ? store.selectedDeviceTopupPlan : store.selectedTopupPlan).toEqual(refreshed);
      expect(devices ? store.deviceTopupModalOpen : store.topupModalOpen).toBe(true);
      expect(store.selectedMethod).toBe("card");
      expect(deps.openExternalLink).not.toHaveBeenCalled();
      expect(deps.showToast).toHaveBeenCalledWith("wa_subscription_days_quote_stale");
      expect(store.payBusy).toBe(false);
    }
  );

  it("refuses day payment without an eligible server quote", async () => {
    const { store, billing, deps } = makeBillingStore();
    store.update((state) => ({
      ...state,
      selectedTopupPlan: { traffic_gb: 25 },
      selectedMethod: "card",
    }));
    await store.createTopupPayment({ paymentMethod: "subscription_days" });
    expect(billing.postPayment).not.toHaveBeenCalled();
    expect(deps.showToast).toHaveBeenCalledWith("wa_subscription_days_unavailable");
  });
  it("offers another method after a provider rejection over HTTP 502", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        Response.json({ ok: false, error: "payment_provider_unavailable" }, { status: 502 })
      )
    );
    const client = createApiClient();
    const onProviderUnavailable = vi.fn();
    const { store, deps } = makeBillingStore({
      billing: { postPayment: () => client.api("/payments", { method: "POST" }) },
    });
    store.update((state) => ({
      ...state,
      selectedPlan: { id: "monthly", months: 3, price: 790 },
      selectedMethod: "wata",
      paymentModalOpen: true,
    }));

    await store.createPayment({ onProviderUnavailable });

    expect(onProviderUnavailable).toHaveBeenCalledExactlyOnceWith("wata");
    expect(deps.showToast).not.toHaveBeenCalled();
    expect(store).toMatchObject({ paymentModalOpen: true, selectedMethod: "wata", payBusy: false });
  });

  it.each(["createTopupPayment", "createDeviceTopupPayment", "createTariffChangePayment"] as const)(
    "%s reports provider failure and retains the selected purchase",
    async (action) => {
      const onProviderUnavailable = vi.fn();
      const { store, billing, deps } = makeBillingStore({
        billing: {
          postPayment: vi
            .fn()
            .mockResolvedValue({ ok: false, error: "payment_provider_unavailable" }),
        },
      });
      store.update((state) => ({
        ...state,
        selectedTopupPlan: { id: "traffic", traffic_gb: 50 },
        selectedDeviceTopupPlan: { id: "devices", device_count: 2 },
        selectedChangeAction: { mode: "buy_period", months: 3 },
        selectedChangeTarget: {
          tariff_key: "standard",
          title: "Standard",
          description: "",
          billing_model: "period",
          actions: [],
        },
        selectedMethod: "wata",
      }));
      await store[action]({ onProviderUnavailable, balanceSource: "user" });
      expect(onProviderUnavailable).toHaveBeenCalledExactlyOnceWith("wata");
      expect(billing.postPayment).toHaveBeenCalledOnce();
      expect(store).toMatchObject({
        selectedMethod: "wata",
        selectedTopupPlan: { id: "traffic" },
        selectedDeviceTopupPlan: { id: "devices" },
        selectedChangeTarget: { tariff_key: "standard" },
      });
      expect(deps.showToast).not.toHaveBeenCalled();
    }
  );

  it("reports definitive provider failure without changing purchase context or retrying", async () => {
    const onProviderUnavailable = vi.fn();
    const { store, deps, billing } = makeBillingStore({
      billing: {
        postPayment: vi
          .fn()
          .mockResolvedValue({ ok: false, error: "payment_provider_unavailable" }),
      },
    });
    const plan = { id: "monthly", months: 3, price: 790, tariff_key: "standard" };
    store.update((state) => ({
      ...state,
      selectedPlan: plan,
      selectedMethod: "wata",
      selectedTariffKey: "standard",
      paymentModalOpen: true,
      checkoutPromoAppliedCode: "SAVE20",
      renewHwidDevices: true,
    }));
    const options = {
      onProviderUnavailable,
      balanceSource: "user" as const,
      checkoutAddons: { device_count: 2, regular_limit_gb: null, premium_limit_gb: null },
      payerEmail: "user@example.com",
      payerPhone: "+79991234567",
    };
    await store.createPayment(options);
    expect(onProviderUnavailable).toHaveBeenCalledExactlyOnceWith("wata");
    expect(billing.postPayment).toHaveBeenCalledOnce();
    expect(billing.planPaymentBody).toHaveBeenCalledWith(
      plan,
      "wata",
      expect.objectContaining({
        balanceSource: "user",
        checkoutAddons: options.checkoutAddons,
        payerEmail: "user@example.com",
        payerPhone: "+79991234567",
        promoCode: "SAVE20",
      })
    );
    expect(store).toMatchObject({
      selectedPlan: plan,
      selectedMethod: "wata",
      selectedTariffKey: "standard",
      checkoutPromoAppliedCode: "SAVE20",
      renewHwidDevices: true,
      paymentModalOpen: true,
      payBusy: false,
    });
    expect(deps.showToast).not.toHaveBeenCalled();
    expect(deps.openExternalLink).not.toHaveBeenCalled();
  });

  it.each(["payment_failed", "invalid_plan", "balance_insufficient"])(
    "does not suggest methods for %s",
    async (error) => {
      const onProviderUnavailable = vi.fn();
      const { store, deps } = makeBillingStore({
        billing: { postPayment: vi.fn().mockRejectedValue({ error }) },
      });
      store.update((state) => ({
        ...state,
        selectedPlan: { id: "monthly" },
        selectedMethod: "wata",
      }));
      await store.createPayment({ onProviderUnavailable });
      expect(onProviderUnavailable).not.toHaveBeenCalled();
      expect(deps.showToast).toHaveBeenCalledOnce();
    }
  );

  it.each(["wata_subscription", "rollypay_subscription", "platega_subscription"])(
    "selects the first compatible method before quoting a code from %s",
    async (recurringMethod) => {
      const { store, billing } = makeBillingStore({
        getMethods: () => [
          { id: recurringMethod },
          { id: "disabled", disabled: true },
          { id: "minimum", min_amount: 500, min_currency: "RUB" },
          { id: "card" },
          { id: "crypto" },
        ],
        billing: {
          quotePromo: vi.fn().mockResolvedValue({
            ok: true,
            valid: true,
            code: "SAVE20",
            discount_percent: 20,
            effective_amount: 240,
          }),
        },
      });
      store.openPaymentModal(
        false,
        false,
        [],
        { active: false },
        [{ id: "monthly", price: 300, currency: "RUB" }],
        recurringMethod,
        { preferredPlanId: "monthly" }
      );

      store.setCheckoutPromoInput(" SAVE20 ");
      expect(store.selectedMethod).toBe("card");
      await store.applyCheckoutPromo();
      expect(billing.quotePromo).toHaveBeenCalledOnce();
      expect(billing.quotePromo).toHaveBeenCalledWith(
        expect.objectContaining({ method: "card", promo_code: "SAVE20", auto_suggest: false })
      );
      expect(store.checkoutPromoAppliedCode).toBe("SAVE20");
    }
  );

  it.each([false, true])(
    "selects a compatible method for a prefilled checkout code (suggested=%s)",
    async (suggested) => {
      const { store, billing } = makeBillingStore({
        getMethods: () => [{ id: "wata_subscription" }, { id: "card" }],
        billing: {
          quotePromo: vi.fn().mockResolvedValue({
            ok: true,
            valid: true,
            code: "SAVE20",
            discount_percent: 20,
            effective_amount: 240,
          }),
        },
      });
      if (!suggested) store.setCheckoutPromoInput("SAVE20");
      store.openPaymentModal(
        false,
        false,
        [],
        { active: false },
        [{ id: "monthly", price: 300 }],
        "wata_subscription",
        { preferredPlanId: "monthly", ...(suggested ? { suggestedPromoCode: "SAVE20" } : {}) }
      );
      if (!suggested) await store.applyCheckoutPromo();
      await vi.waitFor(() => expect(store.checkoutPromoAppliedCode).toBe("SAVE20"));
      expect(store.selectedMethod).toBe("card");
      expect(billing.quotePromo).toHaveBeenCalledOnce();
      expect(billing.quotePromo).toHaveBeenCalledWith(
        expect.objectContaining({ method: "card", promo_code: "SAVE20", auto_suggest: suggested })
      );
    }
  );

  it.each([false, true])(
    "stops a review without success or failure messages (paid=%s)",
    async (paid) => {
      vi.useFakeTimers();
      const onPaymentReview = vi.fn();
      const loadData = vi.fn().mockResolvedValue({});
      const { store, deps, billing } = makeBillingStore({
        onPaymentReview,
        loadData,
        billing: {
          fetchPaymentStatus: vi.fn().mockResolvedValue({
            ok: true,
            paid,
            status: "succeeded_pending_review",
          }),
        },
      });
      await store.resumePendingPayment({
        payment_id: 17,
        payment_url: "https://pay.example/17",
        provider: "yookassa",
        sale_mode: "subscription",
      } as Parameters<typeof store.resumePendingPayment>[0]);
      loadData.mockRejectedValueOnce(new Error("profile refresh unavailable"));

      await vi.advanceTimersByTimeAsync(12000);
      expect(billing.fetchPaymentStatus).toHaveBeenCalledOnce();
      expect(onPaymentReview).toHaveBeenCalledOnce();
      expect(deps.showToast).toHaveBeenCalledWith("wa_payment_pending_review");
      expect(deps.showToast).not.toHaveBeenCalledWith("wa_payment_success");
      expect(deps.showToast).not.toHaveBeenCalledWith("wa_payment_create_failed");
      expect(deps.showToast).not.toHaveBeenCalledWith("wa_pending_payment_canceled");
      expect(vi.getTimerCount()).toBe(0);
    }
  );

  it("announces paid finalization once and reports success only after fulfillment", async () => {
    vi.useFakeTimers();
    const { store, deps, billing } = makeBillingStore({
      billing: {
        fetchPaymentStatus: vi
          .fn()
          .mockResolvedValueOnce({ ok: true, paid: true, status: "succeeded_pending_finalization" })
          .mockResolvedValueOnce({
            ok: true,
            paid: false,
            status: "succeeded_pending_finalization",
          })
          .mockResolvedValue({ ok: true, paid: true, status: "succeeded" }),
      },
    });
    await store.resumePendingPayment({
      payment_id: 17,
      payment_url: "https://pay.example/17",
      provider: "yookassa",
      sale_mode: "subscription",
    } as Parameters<typeof store.resumePendingPayment>[0]);

    await vi.advanceTimersByTimeAsync(3500);
    expect(billing.fetchPaymentStatus).toHaveBeenCalledTimes(2);
    expect(
      deps.showToast.mock.calls.filter(([message]) => message === "wa_payment_pending_finalization")
    ).toHaveLength(1);
    expect(deps.showToast).not.toHaveBeenCalledWith("wa_payment_success");
    await vi.advanceTimersByTimeAsync(2000);
    expect(billing.fetchPaymentStatus).toHaveBeenCalledTimes(3);
    expect(deps.showToast).toHaveBeenCalledWith("wa_payment_success");
    expect(deps.showToast).not.toHaveBeenCalledWith("wa_payment_create_failed");
    expect(vi.getTimerCount()).toBe(0);
  });

  it.each([
    { active: true, tariff_key: "current" },
    { active: true, tariff_key: "basic", balance_renewal_eligible_tariff_key: "current" },
  ])("opens the renewal tariff directly for %o on repeated clicks", (subscription) => {
    const { store } = makeBillingStore();
    const catalog = [{ key: "basic" }, { key: "current" }] as unknown as Parameters<
      typeof store.openPaymentModal
    >[2];
    const plans = [
      { id: "basic-month", tariff_key: "basic" },
      { id: "current-month", tariff_key: "current" },
    ];
    for (let attempt = 0; attempt < 2; attempt++) {
      store.openPaymentModal(true, false, catalog, subscription, plans, "card");
      expect(store).toMatchObject({
        paymentModalOpen: true,
        paymentStep: "checkout",
        selectedTariffKey: "current",
        selectedPlan: plans[1],
      });
      store.closePaymentModal();
    }
  });

  it("uses the current tariff instead of the default for a generic checkout entry", () => {
    const { store, billing } = makeBillingStore();
    store.openPaymentModal(
      true,
      false,
      [{ key: "basic", is_default: true }, { key: "current" }] as unknown as Parameters<
        typeof store.openPaymentModal
      >[2],
      { active: true, tariff_key: "current" },
      [
        { id: "basic-month", tariff_key: "basic" },
        { id: "current-month", tariff_key: "current" },
      ],
      "card",
      { selectDefaultTariff: true, preferCheckout: true }
    );
    expect(store.paymentStep).toBe("checkout");
    expect(store.selectedTariffKey).toBe("current");
    expect(store.selectedPlan?.id).toBe("current-month");
    expect(billing.notifyPlansViewed).toHaveBeenCalledWith({
      plans_count: 1,
      tariff_key: "current",
    });
  });

  it("localizes the required tariff switch when a payment is rejected", async () => {
    const { store, deps } = makeBillingStore({
      billing: {
        postPayment: vi.fn().mockRejectedValue({
          error: "tariff_switch_required",
          message: "Switch the active tariff before purchasing its renewal",
        }),
      },
    });
    store.update((state) => ({ ...state, selectedPlan: { id: "other" }, selectedMethod: "card" }));
    await store.createPayment();
    expect(deps.showToast).toHaveBeenCalledWith("wa_tariff_switch_required");
  });

  it("localizes a changed balance without opening an external payment", async () => {
    const { store, deps } = makeBillingStore({
      billing: {
        postPayment: vi.fn().mockResolvedValue({
          ok: false,
          error: "balance_insufficient",
          message: "Balance does not cover the current quote",
        }),
      },
    });
    store.update((state) => ({
      ...state,
      selectedPlan: { id: "plan", price: 100 },
      paymentModalOpen: true,
    }));
    await store.createPayment({ balanceSource: "user", balanceOnly: true });
    expect(deps.showToast).toHaveBeenCalledWith("wa_balance_quote_changed");
    expect(deps.openExternalLink).not.toHaveBeenCalled();
    expect(store.paymentModalOpen).toBe(true);
  });

  it.each(["user", "partner"] as const)(
    "submits a fully funded %s purchase without an external method",
    async (balanceSource) => {
      const { store, billing } = makeBillingStore();
      store.openPaymentModal(
        false,
        false,
        [],
        { active: false },
        [{ id: "plan", price: 100 }],
        "",
        { preferCheckout: true }
      );
      store.update((state) => ({ ...state, selectedPlan: { id: "plan", price: 100 } }));
      await store.createPayment({ balanceSource, balanceOnly: true });
      expect(billing.planPaymentBody).toHaveBeenCalledWith(
        expect.objectContaining({ id: "plan" }),
        "balance",
        expect.objectContaining({ balanceSource })
      );
      expect(billing.postPayment).toHaveBeenCalledOnce();
    }
  );

  it.each(["stars", "tribute", "oxapay", "wata_subscription"])(
    "funds a recurring subscription from balance after selecting %s",
    async (selectedMethod) => {
      const { store, billing, deps } = makeBillingStore();
      store.update((state) => ({
        ...state,
        selectedMethod,
        selectedPlan: {
          id: "plan",
          price: 290,
          stars_price: 145,
          currency: "RUB",
          hwid_renewal: { available: true, price: 40, currency: "RUB" },
        },
        renewHwidDevices: true,
      }));
      await store.createPayment({
        balanceSource: "user",
        balanceOnly: true,
        balanceAutoRenew: true,
        checkoutAddons: { device_count: 0, regular_limit_gb: 300, premium_limit_gb: 50 },
      });
      expect(billing.planPaymentBody).toHaveBeenCalledWith(
        expect.objectContaining({ currency: "RUB", stars_price: 145 }),
        "balance",
        expect.objectContaining({
          balanceSource: "user",
          balanceAutoRenew: true,
          renewHwidDevices: true,
          checkoutAddons: { device_count: 0, regular_limit_gb: 300, premium_limit_gb: 50 },
        })
      );
      expect(store.selectedMethod).toBe(selectedMethod);
      expect(deps.openExternalLink).not.toHaveBeenCalled();
    }
  );

  it.each(["stars", "tribute"])(
    "quotes codes in monetary balance currency while preserving the %s picker value",
    async (selectedMethod) => {
      const { store, billing } = makeBillingStore({
        getMethods: () => [{ id: selectedMethod }, { id: "card" }],
        billing: {
          quotePromo: vi.fn().mockResolvedValue({
            ok: true,
            valid: true,
            code: "SAVE20",
            effective_amount: 232,
            currency: "RUB",
            discount_percent: 20,
          }),
        },
      });
      store.update((state) => ({
        ...state,
        paymentModalOpen: true,
        selectedMethod,
        selectedPlan: { id: "plan", price: 290, stars_price: 145, currency: "RUB" },
      }));
      await store.applyCheckoutPromo({ paymentMethod: "balance", updateContextOnly: true });
      expect(billing.quotePromo).not.toHaveBeenCalled();
      store.setCheckoutPromoInput("SAVE20");
      await store.applyCheckoutPromo();
      expect(billing.quotePromo).toHaveBeenLastCalledWith(
        expect.objectContaining({ method: "balance", promo_code: "SAVE20" })
      );
      expect(store.checkoutPromoPriceText).toBe("232 ₽");
      expect(store.selectedMethod).toBe(selectedMethod);
      await store.applyCheckoutPromo({ paymentMethod: selectedMethod, updateContextOnly: true });
      expect(billing.quotePromo).toHaveBeenLastCalledWith(
        expect.objectContaining({ method: selectedMethod, promo_code: "SAVE20" })
      );
    }
  );

  it("completes an order that a code left nothing to pay for without naming a balance", async () => {
    const { store, billing } = makeBillingStore();
    store.update((state) => ({
      ...state,
      paymentModalOpen: true,
      selectedMethod: "",
      selectedPlan: { id: "plan", price: 290 },
    }));
    await store.createPayment({ balanceSource: null, balanceOnly: true });
    expect(billing.planPaymentBody).toHaveBeenCalledWith(
      expect.objectContaining({ id: "plan" }),
      "balance",
      expect.objectContaining({ balanceSource: null })
    );
    expect(billing.postPayment).toHaveBeenCalledOnce();
  });

  it("keeps an applied code when the window closes with the balance on", async () => {
    const { store, billing } = makeBillingStore({
      getMethods: () => [{ id: "card" }],
      billing: {
        quotePromo: vi.fn().mockResolvedValue({
          ok: true,
          valid: true,
          code: "SAVE20",
          effective_amount: 232,
          currency: "RUB",
          discount_percent: 20,
        }),
      },
    });
    const plans = [{ id: "plan", price: 290, currency: "RUB" }];
    const open = () =>
      store.openPaymentModal(false, false, [], { active: false }, plans, "card", {
        preferCheckout: true,
      });
    open();
    store.update((state) => ({ ...state, selectedPlan: plans[0] }));
    await store.applyCheckoutPromo({ paymentMethod: "balance" });
    store.setCheckoutPromoInput("SAVE20");
    await store.applyCheckoutPromo();
    store.closePaymentModal();
    // The closed window lets the balance go: nothing is asked and nothing is called wrong.
    vi.mocked(billing.quotePromo).mockClear();
    await store.applyCheckoutPromo({ paymentMethod: "card", updateContextOnly: true });
    expect(billing.quotePromo).not.toHaveBeenCalled();
    expect(store).toMatchObject({
      checkoutPromoAppliedCode: "SAVE20",
      checkoutPromoIsError: false,
    });
    open();
    expect(store).toMatchObject({
      checkoutPromoAppliedCode: "SAVE20",
      checkoutPromoIsError: false,
      checkoutPromoDiscountPercent: 20,
      checkoutPromoPriceText: "",
    });
    expect(billing.quotePromo).not.toHaveBeenCalled();
  });

  it("opens payment modal on preferred default tariff checkout", () => {
    const { store, billing } = makeBillingStore();

    store.openPaymentModal(
      true,
      false,
      [{ key: "pro", is_default: true }] as unknown as Parameters<typeof store.openPaymentModal>[2],
      { active: false },
      [{ id: "plan-1", tariff_key: "pro" }],
      "card",
      { selectDefaultTariff: true, preferCheckout: true }
    );

    expect(store).toMatchObject({
      paymentModalOpen: true,
      paymentStep: "checkout",
      selectedTariffKey: "pro",
      selectedPlan: { id: "plan-1", tariff_key: "pro" },
      selectedMethod: "card",
      renewHwidDevices: true,
      // Only a link that names a period (or a plan) is the customer's own choice.
      paymentPlanRequested: false,
    });
    expect(billing.notifyPlansViewed).toHaveBeenCalledWith({
      plans_count: 1,
      tariff_key: "pro",
    });
  });

  it("selects the requested plan period and retains flexible checkout presets", () => {
    const { store } = makeBillingStore();
    const preset = { deviceTotal: 5, regularLimitGb: 300, premiumLimitGb: 100 };

    store.openPaymentModal(
      true,
      false,
      [{ key: "pro", is_default: true }] as unknown as Parameters<typeof store.openPaymentModal>[2],
      { active: false },
      [
        { id: "pro-1", tariff_key: "pro", months: 1 },
        { id: "pro-6", tariff_key: "pro", months: 6 },
      ],
      "card",
      {
        preferredPlanId: "pro",
        preferredTariffKey: "pro",
        preferredMonths: 6,
        checkoutAddonPreset: preset,
      }
    );

    expect(store).toMatchObject({
      paymentModalOpen: true,
      paymentStep: "checkout",
      selectedTariffKey: "pro",
      selectedPlan: { id: "pro-6", months: 6 },
      checkoutAddonPreset: preset,
      paymentPlanRequested: true,
    });
  });

  it("loads topup options and selects the first plan", async () => {
    const { store, billing } = makeBillingStore({
      billing: {
        fetchTopupOptions: vi.fn().mockResolvedValue({
          ok: true,
          topup_kind: "premium",
          tariff_key: "pro",
          plans: [{ id: "topup-1" }, { id: "topup-2" }],
        }),
      },
    });

    store.openTopupModal("premium", "card");

    await vi.waitFor(() => expect(billing.fetchTopupOptions).toHaveBeenCalledWith("premium"));
    await vi.waitFor(() =>
      expect(store).toMatchObject({
        topupModalOpen: true,
        topupKind: "premium",
        selectedMethod: "card",
        tariffActionBusy: false,
        selectedTopupPlan: { id: "topup-1" },
      })
    );
  });

  it("applies checkout code quote and includes it in payment creation", async () => {
    const { store, deps, billing } = makeBillingStore({
      t: translateFallback,
      billing: {
        postPayment: vi.fn().mockResolvedValue({
          ok: true,
          action: "invoice_sent",
          payment_id: "pay-1",
        }),
        quotePromo: vi.fn().mockResolvedValue({
          ok: true,
          valid: true,
          code: "SAVE10",
          effect_summary: "-10%",
          discount_percent: 10,
          applies_to: "subscription",
          min_subscription_months: null,
          min_traffic_gb: null,
          effective_amount: 90,
        }),
      },
    });

    store.openPaymentModal(
      true,
      false,
      [{ key: "pro", is_default: true }] as unknown as Parameters<typeof store.openPaymentModal>[2],
      { active: false },
      [{ id: "plan-1", tariff_key: "pro" }],
      "card",
      { selectDefaultTariff: true, preferCheckout: true }
    );
    store.setCheckoutPromoInput("SAVE10");

    await store.applyCheckoutPromo();
    await store.createPayment({ usePartnerBalance: true });

    expect(billing.quotePromo).toHaveBeenCalledWith({
      auto_suggest: false,
      plan: { id: "plan-1", tariff_key: "pro" },
      method: "card",
      options: { renewHwidDevices: false },
      promo_code: "SAVE10",
    });
    expect(store).toMatchObject({
      checkoutPromoInput: "SAVE10",
      checkoutPromoAppliedCode: "SAVE10",
      checkoutPromoPriceText: "90 ₽",
      checkoutPromoStatus: "10% discount",
      checkoutPromoDiscountPercent: 10,
      checkoutPromoAppliesTo: "subscription",
    });
    expect(billing.planPaymentBody).toHaveBeenLastCalledWith(
      { id: "plan-1", tariff_key: "pro" },
      "card",
      {
        promoCode: "SAVE10",
        renewHwidDevices: false,
        usePartnerBalance: true,
      }
    );
    expect(deps.loadData).toHaveBeenCalledWith({ fresh: true, preserveView: true });

    store.clearCheckoutPromo();
    expect(store.checkoutPromoAppliedCode).toBe("");
  });

  it("automatically applies a suggested personal code and lets the user remove it", async () => {
    const { store, billing } = makeBillingStore({
      t: translateFallback,
      billing: {
        quotePromo: vi.fn().mockResolvedValue({
          ok: true,
          valid: true,
          code: "PERSONAL20",
          effect_summary: "-20%",
          discount_percent: 20,
          applies_to: "subscription",
          effective_amount: 80,
        }),
      },
    });

    store.openPaymentModal(
      true,
      false,
      [{ key: "pro", is_default: true }] as unknown as Parameters<typeof store.openPaymentModal>[2],
      { active: false },
      [{ id: "plan-1", tariff_key: "pro" }],
      "card",
      {
        selectDefaultTariff: true,
        preferCheckout: true,
        suggestedPromoCode: "PERSONAL20",
      }
    );

    await vi.waitFor(() => expect(store.checkoutPromoAppliedCode).toBe("PERSONAL20"));
    expect(billing.quotePromo).toHaveBeenCalledOnce();
    expect(store.checkoutPromoStatus).toBe("20% discount");

    store.clearCheckoutPromo();
    expect(store).toMatchObject({
      checkoutPromoInput: "",
      checkoutPromoAppliedCode: "",
      checkoutPromoAutoApply: false,
    });
    expect(billing.quotePromo).toHaveBeenCalledOnce();
  });

  it("keeps fiat pricing for bonus-day promos when Stars are also configured", async () => {
    const { store } = makeBillingStore({
      billing: {
        quotePromo: vi.fn().mockResolvedValue({
          ok: true,
          valid: true,
          code: "BONUS7",
          effect_summary: "+7 days",
          discount_percent: 0,
          applies_to: "subscription",
          effective_amount: 299,
          effective_stars: 150,
          currency: "RUB",
        }),
      },
    });

    store.openPaymentModal(
      false,
      false,
      [],
      { active: false },
      [{ id: "plan-1", price: 299, stars_price: 150, currency: "RUB" }],
      "yookassa"
    );
    store.update((state) => ({
      ...state,
      selectedPlan: { id: "plan-1", price: 299, stars_price: 150, currency: "RUB" },
    }));
    store.setCheckoutPromoInput("BONUS7");

    await store.applyCheckoutPromo();

    expect(store.checkoutPromoPriceText).toBe("299 ₽");
    expect(store.checkoutPromoStatus).toBe("+7 days");
  });

  it("sends a retained code only for purchases that meet its duration requirement", async () => {
    const { store, billing } = makeBillingStore({
      billing: {
        quotePromo: vi.fn().mockResolvedValue({
          ok: true,
          valid: false,
          payable: false,
          period_mismatch: true,
          code: "SAVE90",
          discount_percent: 25,
          min_subscription_days: 90,
        }),
        postPayment: vi.fn().mockResolvedValue({ ok: false, error: "payment_unavailable" }),
      },
    });
    store.update((state) => ({
      ...state,
      paymentModalOpen: true,
      selectedMethod: "card",
      selectedPlan: { id: "short", duration_days: 30, price: 399 },
    }));
    store.setCheckoutPromoInput("save90");
    await store.applyCheckoutPromo();
    expect(store).toMatchObject({
      checkoutPromoInput: "SAVE90",
      checkoutPromoAppliedCode: "SAVE90",
      checkoutPromoIsError: false,
      checkoutPromoDiscountPercent: 25,
      checkoutPromoMinSubscriptionDays: 90,
    });
    await store.createPayment();
    expect(billing.planPaymentBody).toHaveBeenLastCalledWith(
      expect.objectContaining({ id: "short" }),
      "card",
      expect.objectContaining({ promoCode: null })
    );

    store.selectedPlan = { id: "long", duration_days: 90, price: 949 };
    await store.createPayment();
    expect(billing.planPaymentBody).toHaveBeenLastCalledWith(
      expect.objectContaining({ id: "long" }),
      "card",
      expect.objectContaining({ promoCode: "SAVE90" })
    );
  });

  it("does not call Telegram openInvoice outside a Mini App", async () => {
    const openInvoice = vi.fn();
    const { store, deps } = makeBillingStore({
      billing: {
        postPayment: vi.fn().mockResolvedValue({
          ok: true,
          action: "open_invoice",
          payment_id: "stars-1",
          payment_url: "https://t.me/$invoice",
        }),
      },
      tg: { openInvoice },
      telegramSdk: { hasLaunchParams: vi.fn(() => false) },
    });

    store.openPaymentModal(
      false,
      false,
      [],
      { active: false },
      [{ id: "plan-1", price: 299, stars_price: 150, currency: "RUB" }],
      "stars"
    );
    store.update((state) => ({
      ...state,
      selectedPlan: { id: "plan-1", price: 299, stars_price: 150, currency: "RUB" },
    }));

    await store.createPayment();

    expect(openInvoice).not.toHaveBeenCalled();
    expect(deps.showToast).toHaveBeenCalledWith("wa_payment_stars_telegram_required");
  });

  it("resumes the stored discounted payment link and starts status polling", async () => {
    vi.useFakeTimers();
    const { store, deps, billing } = makeBillingStore({
      billing: {
        fetchPaymentStatus: vi.fn().mockResolvedValue({
          ok: true,
          paid: true,
          status: "succeeded",
        }),
      },
    });
    store.openPaymentModal(
      false,
      false,
      [],
      { active: false },
      [{ id: "plan-1", price: 900, currency: "RUB" }],
      "yookassa",
      { preferredPlanId: "plan-1" }
    );

    await store.resumePendingPayment({
      payment_id: 17,
      payment_url: "https://pay.example/17",
      provider: "yookassa",
      sale_mode: "subscription@pro",
    } as Parameters<typeof store.resumePendingPayment>[0]);

    expect(deps.openExternalLink).toHaveBeenCalledWith("https://pay.example/17", "payment");
    expect(deps.showToast).toHaveBeenCalledWith("wa_pending_payment_opened");
    expect(store.paymentModalOpen).toBe(false);

    await vi.advanceTimersByTimeAsync(1500);
    expect(billing.fetchPaymentStatus).toHaveBeenCalledWith(17);
    vi.useRealTimers();
  });

  it("cancels a pending checkout and reapplies its promo to the selected plan", async () => {
    const { store, deps, billing } = makeBillingStore({
      t: translateFallback,
      billing: {
        cancelPayment: vi.fn().mockResolvedValue({
          ok: true,
          payment_id: 17,
          status: "canceled",
        }),
        quotePromo: vi.fn().mockResolvedValue({
          ok: true,
          valid: true,
          code: "SAVE20",
          effect_summary: "-20%",
          discount_percent: 20,
          applies_to: "subscription",
          effective_amount: 720,
        }),
      },
    });
    store.openPaymentModal(
      false,
      false,
      [],
      { active: false },
      [{ id: "plan-1", price: 900, currency: "RUB" }],
      "yookassa",
      { preferredPlanId: "plan-1" }
    );

    await store.cancelPendingPayment({
      payment_id: 17,
      payment_url: "https://pay.example/17",
      provider: "yookassa",
      promo_code: "SAVE20",
    } as Parameters<typeof store.cancelPendingPayment>[0]);

    expect(billing.cancelPayment).toHaveBeenCalledWith(17);
    expect(deps.loadData).toHaveBeenCalledWith({ fresh: true, preserveView: true });
    expect(billing.quotePromo).toHaveBeenCalledOnce();
    expect(store).toMatchObject({
      paymentModalOpen: true,
      checkoutPromoInput: "SAVE20",
      checkoutPromoAppliedCode: "SAVE20",
      checkoutPromoStatus: "20% discount",
    });
    expect(deps.showToast).toHaveBeenCalledWith("wa_pending_payment_canceled");
  });

  it("keeps a pending promo reserved when provider cancellation is unavailable", async () => {
    const { store, deps, billing } = makeBillingStore({
      billing: {
        cancelPayment: vi.fn().mockResolvedValue({
          ok: false,
          error: "payment_cancel_unavailable",
        }),
      },
    });

    await store.cancelPendingPayment({
      payment_id: 17,
      promo_code: "SAVE20",
    } as Parameters<typeof store.cancelPendingPayment>[0]);

    expect(billing.cancelPayment).toHaveBeenCalledWith(17);
    expect(deps.loadData).not.toHaveBeenCalled();
    expect(deps.showToast).toHaveBeenCalledWith("wa_pending_payment_cancel_unavailable");
  });

  it("applies no-payment tariff changes and refreshes data", async () => {
    const { store, deps, billing } = makeBillingStore({
      billing: {
        postTariffChange: vi.fn().mockResolvedValue({ ok: true }),
      },
    });
    store.update((s) => ({
      ...s,
      selectedChangeTarget: { tariff_key: "plus" } as unknown as NonNullable<
        typeof s.selectedChangeTarget
      >,
      selectedChangeAction: { mode: "switch", kind: "now" },
      changeConfirmOpen: true,
      changeModalOpen: true,
    }));

    await store.applyTariffChange();

    expect(billing.postTariffChange).toHaveBeenCalledWith({
      tariff_key: "plus",
      mode: "switch",
    });
    expect(deps.showToast).toHaveBeenCalledWith("wa_tariff_change_applied");
    expect(deps.loadData).toHaveBeenCalled();
    expect(store).toMatchObject({
      changeConfirmOpen: false,
      changeModalOpen: false,
      changeOptions: null,
      tariffActionBusy: false,
    });
  });
});
