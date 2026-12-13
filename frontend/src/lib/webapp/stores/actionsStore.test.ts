import { describe, expect, it, vi } from "vitest";

import { createActionsStore } from "./actionsStore.js";
type TestOverrides = Record<string, unknown>;

function makeActionsStore(overrides: TestOverrides = {}) {
  const deps = {
    api: vi.fn(),
    loadData: vi.fn(),
    maybeShowActivationSuccessDialog: vi.fn(),
    showToast: vi.fn(),
    startCheckoutPromo: vi.fn(),
    prefillCheckoutPromo: vi.fn(),
    t: (key: string, params: Record<string, unknown> = {}, fallback = "") =>
      String(fallback || key).replace(/\{(\w+)\}/g, (_, name) =>
        String(params[name] ?? `{${name}}`)
      ),
    termUnitLabel: (value: number) => (value === 1 ? "day" : "days"),
    ...overrides,
  };
  return { deps, store: createActionsStore(deps) };
}

describe("actionsStore", () => {
  it("opens checkout from a banner with its code and, when given, its plan", () => {
    const { deps, store } = makeActionsStore();
    store.openCheckoutWithPromo(" START30 ", "standard:period:1");
    store.openCheckoutWithPromo("SAVE10");
    store.openCheckoutWithPromo("  ");
    expect(deps.startCheckoutPromo.mock.calls).toEqual([
      ["START30", { planId: "standard:period:1" }],
      ["SAVE10", { planId: null }],
    ]);
  });

  it("shows plan changes before spending the code and submits the displayed target once", async () => {
    const api = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        requires_confirmation: true,
        target_tariff_key: "premium",
        message: "Standard → Premium",
        code: "UPGRADE",
      })
      .mockResolvedValueOnce({
        ok: true,
        target_tariff_key: "premium",
        target_tariff_name: "Premium",
        end_date: "2026-12-30T21:30:00+00:00",
        end_date_text: "30.12.2026 21:30",
      });
    const { store } = makeActionsStore({
      api,
      currentLang: () => "en",
      t: (key: string, params: Record<string, unknown> = {}) =>
        key === "wa_promo_tariff_success" ? `Plan changed to ${String(params.tariff)}` : key,
    });
    store.setPromoCode("UPGRADE");
    await store.applyPromo();
    expect(store.promoDeeplinkStatus).toBe("confirm_tariff");
    expect(api).toHaveBeenCalledTimes(1);
    await Promise.all([store.confirmTariffUpgrade(), store.confirmTariffUpgrade()]);
    expect(api).toHaveBeenCalledTimes(2);
    expect(JSON.parse(api.mock.calls[1][1].body)).toEqual({
      code: "UPGRADE",
      confirmed_target: "premium",
    });
    expect(store.promoDeeplinkStatus).toBe("activated");
    expect(store.promoDeeplinkMessage).toBe("Plan changed to Premium");
  });

  it("opens checkout for checkout-only promo codes", async () => {
    const { deps, store } = makeActionsStore({
      api: vi.fn().mockResolvedValue({
        ok: true,
        requires_checkout: true,
        code: "SAVE10",
        effect_summary: "-10%",
      }),
    });

    store.setPromoCode("SAVE10");
    await store.applyPromo();

    expect(store).toMatchObject({
      promoCheckoutCode: "SAVE10",
      promoCheckoutSummary: "-10%",
      promoIsError: false,
      promoStatus: "-10%",
    });
    expect(deps.loadData).not.toHaveBeenCalled();
    expect(deps.startCheckoutPromo).toHaveBeenCalledWith("SAVE10");
  });

  it("clears stale promo result state when promo input changes", async () => {
    const { store } = makeActionsStore({
      api: vi.fn().mockResolvedValue({
        ok: true,
        requires_checkout: true,
        code: "SAVE10",
        effect_summary: "-10%",
      }),
    });

    store.setPromoCode("SAVE10");
    await store.applyPromo();
    store.setPromoCode("");

    expect(store).toMatchObject({
      promoCheckoutCode: "",
      promoCheckoutSummary: "",
      promoCode: "",
      promoFieldError: "",
      promoIsError: false,
      promoStatus: "",
    });
  });

  it("opens checkout from a deeplink when the code applies at checkout", async () => {
    const { deps, store } = makeActionsStore({
      api: vi.fn().mockResolvedValue({
        ok: true,
        status: "requires_checkout",
        code: "SAVE10",
        effect_summary: "-10%",
      }),
    });

    await store.handlePromoDeeplink("save10");

    expect(deps.startCheckoutPromo).toHaveBeenCalledWith("SAVE10");
    expect(store.promoDeeplinkOpen).toBe(false);
  });

  it("only prefills the code when another deeplink modal is already open", async () => {
    const { deps, store } = makeActionsStore({
      api: vi.fn().mockResolvedValue({
        ok: true,
        status: "requires_checkout",
        code: "SAVE10",
        effect_summary: "-10%",
      }),
    });

    await store.handlePromoDeeplink("save10", { modalOpened: true });

    expect(deps.prefillCheckoutPromo).toHaveBeenCalledWith("SAVE10");
    expect(deps.startCheckoutPromo).not.toHaveBeenCalled();
  });

  it("activates standalone codes immediately and shows the success dialog", async () => {
    const api = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        status: "standalone",
        code: "GIFT7",
        bonus_days: 7,
        effect_summary: "+7 days",
      })
      .mockResolvedValueOnce({ ok: true, end_date_text: "31.05.2026" });
    const { deps, store } = makeActionsStore({ api });

    await store.handlePromoDeeplink("gift7");

    expect(api).toHaveBeenCalledTimes(2);
    expect(api.mock.calls[1][0]).toBe("/promo/apply");
    expect(store).toMatchObject({
      promoDeeplinkOpen: true,
      promoDeeplinkStatus: "activated",
      promoDeeplinkCode: "GIFT7",
      promoDeeplinkEffectSummary: "+7 days of subscription time",
    });
    expect(deps.loadData).toHaveBeenCalledWith({ fresh: true });
    expect(deps.startCheckoutPromo).not.toHaveBeenCalled();
  });

  it("localizes all structured effects before showing the success dialog", async () => {
    const api = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        status: "standalone",
        code: "GIFT3",
        bonus_days: 3,
        regular_traffic_gb: 5.5,
        premium_traffic_gb: 2,
        effect_summary: "+3 days, +5.5 GB regular, +2 GB premium",
      })
      .mockResolvedValueOnce({ ok: true });
    const translations: Record<string, string> = {
      wa_promo_effect_bonus_days: "+{value} {unit} подписки",
      wa_promo_effect_regular_traffic: "+{value} ГБ обычного трафика",
      wa_promo_effect_premium_traffic: "+{value} ГБ премиум-трафика",
    };
    const t = (key: string, params: Record<string, unknown> = {}, fallback = "") =>
      String(translations[key] || fallback || key).replace(/\{(\w+)\}/g, (_, name) =>
        String(params[name] ?? `{${name}}`)
      );
    const { store } = makeActionsStore({ api, t, termUnitLabel: () => "дня" });

    await store.handlePromoDeeplink("gift3");

    expect(store.promoDeeplinkEffectSummary).toBe(
      "+3 дня подписки, +5.5 ГБ обычного трафика, +2 ГБ премиум-трафика"
    );
  });

  it("falls back to checkout when the code turns checkout-only during activation", async () => {
    const api = vi
      .fn()
      .mockResolvedValueOnce({ ok: true, status: "standalone", code: "GIFT7" })
      .mockResolvedValueOnce({ ok: true, requires_checkout: true, code: "GIFT7" });
    const { deps, store } = makeActionsStore({ api });

    await store.handlePromoDeeplink("gift7");

    expect(deps.startCheckoutPromo).toHaveBeenCalledWith("GIFT7");
    expect(store.promoDeeplinkOpen).toBe(false);
  });

  it("shows an explanatory dialog when the code was already used", async () => {
    const { deps, store } = makeActionsStore({
      api: vi.fn().mockResolvedValue({
        ok: true,
        status: "already_used",
        code: "GIFT7",
        message: "You already activated GIFT7 on 01.06.2026.",
      }),
    });

    await store.handlePromoDeeplink("gift7");

    expect(store).toMatchObject({
      promoDeeplinkOpen: true,
      promoDeeplinkStatus: "already_used",
      promoDeeplinkMessage: "You already activated GIFT7 on 01.06.2026.",
    });
    expect(deps.startCheckoutPromo).not.toHaveBeenCalled();
  });

  it("shows an invalid-code dialog for unknown codes", async () => {
    const { store } = makeActionsStore({
      api: vi.fn().mockResolvedValue({
        ok: true,
        status: "not_found",
        code: "NOPE",
        message: "Promo code NOPE not found.",
      }),
    });

    await store.handlePromoDeeplink("nope");

    expect(store).toMatchObject({
      promoDeeplinkOpen: true,
      promoDeeplinkStatus: "invalid",
      promoDeeplinkMessage: "Promo code NOPE not found.",
    });
  });

  it("shows an error dialog when the status check fails", async () => {
    const { store } = makeActionsStore({
      api: vi.fn().mockRejectedValue(new TypeError("Failed to fetch")),
      t: (key: string) => key,
    });

    await store.handlePromoDeeplink("gift7");

    expect(store).toMatchObject({
      promoDeeplinkOpen: true,
      promoDeeplinkStatus: "error",
      promoDeeplinkMessage: "wa_promo_deeplink_check_failed",
    });
  });

  it("shows the invalid dialog when immediate activation fails", async () => {
    const api = vi
      .fn()
      .mockResolvedValueOnce({ ok: true, status: "standalone", code: "GIFT7" })
      .mockResolvedValueOnce({ ok: false, error: "promo_apply_failed", message: "Used up" });
    const { deps, store } = makeActionsStore({ api });

    await store.handlePromoDeeplink("gift7");

    expect(store).toMatchObject({
      promoDeeplinkOpen: true,
      promoDeeplinkStatus: "invalid",
      promoDeeplinkMessage: "Used up",
    });
    expect(deps.loadData).not.toHaveBeenCalled();
  });
});

describe("actionsStore failure texts", () => {
  const t = (key: string) => key;

  function serverFailure(status: number, payload: unknown): Error {
    return Object.assign(new Error("service_unavailable"), { status, payload });
  }

  it("keeps the trial failure the server already translated, also from a 502", async () => {
    const translated = "Translated trial failure";
    const { store, deps } = makeActionsStore({
      t,
      api: vi.fn().mockRejectedValue(
        serverFailure(502, {
          ok: false,
          error: "trial_activation_failed_panel_link",
          message: translated,
        })
      ),
    });
    store.trialCaptcha.ensure = vi.fn(async () => true);

    await store.activateTrial();

    expect(store.trialActivationError).toBe(translated);
    expect(deps.showToast).toHaveBeenCalledWith(translated);
  });

  it.each([
    ["an unknown code", { ok: false, error: "access_denied", message: "Access denied" }],
    ["a server failure", serverFailure(500, {})],
  ])("translates a trial refusal with %s", async (_, failure) => {
    const { store } = makeActionsStore({ t, api: vi.fn().mockRejectedValue(failure) });
    store.trialCaptcha.ensure = vi.fn(async () => true);

    await store.activateTrial();

    expect(store.trialActivationError).toBe("wa_trial_activation_failed");
  });

  it("shows the common text when the trial request cannot reach the server", async () => {
    const { store } = makeActionsStore({
      t,
      api: vi.fn().mockRejectedValue(new TypeError("Failed to fetch")),
    });
    store.trialCaptcha.ensure = vi.fn(async () => true);

    await store.activateTrial();

    expect(store.trialActivationError).toBe("wa_network_error");
  });

  it("translates a failed invite bonus instead of the client's error text", async () => {
    const { store, deps } = makeActionsStore({
      t,
      api: vi.fn().mockRejectedValue(
        serverFailure(500, {
          ok: false,
          error: "referral_welcome_failed",
          message: "Referral welcome bonus failed",
        })
      ),
    });

    await store.claimReferralWelcomeBonus();

    expect(deps.showToast).toHaveBeenCalledWith("wa_referral_welcome_claim_failed");
  });

  it("keeps a refused promo code's translated reason but not a server failure", async () => {
    const api = vi
      .fn()
      .mockResolvedValueOnce({ ok: false, error: "promo_apply_failed", message: "Code used up" })
      .mockRejectedValueOnce(
        serverFailure(500, { ok: false, error: "promo_apply_failed", message: "Promo failed" })
      );
    const { store } = makeActionsStore({ t, api });

    store.setPromoCode("GIFT7");
    await store.applyPromo();
    expect(store.promoStatus).toBe("Code used up");

    store.setPromoCode("GIFT7");
    await store.applyPromo();
    expect(store.promoStatus).toBe("wa_promo_activation_failed");
  });
});
