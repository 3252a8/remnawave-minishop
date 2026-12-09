import { describe, expect, it } from "vitest";
import ru from "../../../../../locales/ru.json";
import en from "../../../../../locales/en.json";

import { subscriptionProviderLabel, tariffBindingSourceLabel } from "./subscriptionSourceLabels";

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
      for (const source of ["admin", "bonus", "promo", "referral", "trial"]) {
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
