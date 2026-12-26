import { describe, expect, it } from "vitest";
import ru from "../../../../../locales/ru.json";
import en from "../../../../../locales/en.json";

import {
  subscriptionActivationPromoCode,
  subscriptionProviderLabel,
  subscriptionProviderWithCode,
  tariffBindingSourceLabel,
} from "./subscriptionSourceLabels";
import { isUnpaidSubscription } from "$lib/webapp/subscriptionSources";

function translator(bundle: Record<string, string>) {
  return (key: string, _params: Record<string, unknown> = {}, fallback = "") =>
    bundle[`admin_${key}`] || fallback;
}

describe("subscription source labels", () => {
  const at = translator(ru as Record<string, string>);

  it("names payment providers instead of showing the stored key", () => {
    expect(subscriptionProviderLabel("yookassa", at)).toBe("YooKassa");
    expect(subscriptionProviderLabel("telegram_stars", at)).toBe("Telegram Stars");
  });

  it("translates non-payment sources and tariff bindings", () => {
    expect(subscriptionProviderLabel("trial", at)).toBe(ru.admin_user_subscription_source_trial);
    expect(subscriptionProviderLabel("admin", at)).toBe(ru.admin_user_subscription_source_admin);
    expect(tariffBindingSourceLabel("payment", at)).toBe(ru.admin_user_tariff_binding_payment);
    expect(tariffBindingSourceLabel("promo", at)).toBe(ru.admin_user_tariff_binding_promo);
  });

  it("tells grants nobody paid for from paid subscriptions", () => {
    for (const source of ["", "admin", "Promo", "referral", "bonus", null])
      expect(isUnpaidSubscription({ provider: source }), String(source)).toBe(true);
    for (const source of ["offline", "platega", "gift", "trial", "user_balance"])
      expect(isUnpaidSubscription({ provider: source }), source).toBe(false);
    expect(isUnpaidSubscription({ provider: "admin", status_from_panel: " Trial " })).toBe(false);
    expect(isUnpaidSubscription({ is_trial: true })).toBe(false);
    expect(isUnpaidSubscription(null)).toBe(false);
    expect(subscriptionProviderLabel("offline", at)).toBe(
      ru.admin_user_subscription_source_offline
    );
  });

  it("extracts and formats the activation code only for promo subscriptions", () => {
    expect(subscriptionActivationPromoCode({ provider: "promo", promo_code: " WELCOME14 " })).toBe(
      "WELCOME14"
    );
    expect(subscriptionActivationPromoCode({ provider: "Promo", promo_code: "FREE100" })).toBe(
      "FREE100"
    );
    expect(subscriptionActivationPromoCode({ provider: "promo", promo_code: "   " })).toBe("");
    expect(subscriptionActivationPromoCode({ provider: "promo", promo_code: null })).toBe("");
    expect(subscriptionActivationPromoCode({ provider: "yookassa", promo_code: "SAVE10" })).toBe(
      ""
    );
    expect(subscriptionActivationPromoCode(null)).toBe("");

    expect(subscriptionProviderWithCode({ provider: "promo", promo_code: "WELCOME14" }, at)).toBe(
      `${ru.admin_user_subscription_source_promo} · WELCOME14`
    );
    expect(subscriptionProviderWithCode({ provider: "promo", promo_code: null }, at)).toBe(
      ru.admin_user_subscription_source_promo
    );
    expect(subscriptionProviderWithCode({ provider: "yookassa", promo_code: "SAVE10" }, at)).toBe(
      "YooKassa"
    );
  });

  it("shows a dash for an empty value", () => {
    expect(subscriptionProviderLabel(null, at)).toBe("—");
    expect(tariffBindingSourceLabel("", at)).toBe("—");
  });

  it("has both base translations for every source", () => {
    for (const [locale, bundle] of Object.entries({ ru, en }) as [
      string,
      Record<string, string>,
    ][]) {
      const translate = translator(bundle);
      for (const source of ["admin", "bonus", "offline", "promo", "referral", "trial"]) {
        expect(bundle[`admin_user_subscription_source_${source}`], `${locale}:${source}`).toBe(
          subscriptionProviderLabel(source, translate)
        );
      }
      for (const source of ["admin", "payment", "promo", "user"]) {
        expect(bundle[`admin_user_tariff_binding_${source}`], `${locale}:${source}`).toBe(
          tariffBindingSourceLabel(source, translate)
        );
      }
    }
  });
});
