/**
 * Docs demo hooks of the checkout builder:
 *   ?mock=checkout-tariffs          four demo tariffs, first purchase
 *   ?mock=checkout-tariffs-renewal  the same tariffs, active "standard"
 *   ?mock=checkout-tariffs-one      one tariff with one period (edge case)
 *   ?checkout_layout=showcase       which built-in template the Mini App gets
 *   ?checkout_notice=1              the notice about a used-up partner code
 *   ?checkout_case=hwid-renewal     special customers and tariffs (checkoutCases.ts)
 *   ?checkout_layout={"based_on":"showcase","window":{...}}
 *                                   a built-in with fields replaced (JSON), for
 *                                   screenshots of option combinations
 */
import { withWindowStyle, type CheckoutSpecialStyle } from "$lib/checkout/specialStyle";
import ru from "../../../../../locales/ru.json";
import en from "../../../../../locales/en.json";
import {
  DEMO_CHECKOUT_TARIFFS,
  demoCheckoutLayout,
  demoCheckoutPaymentMethods,
  demoCheckoutPlans,
  demoTariffChangeOptions,
  looksOver,
} from "$lib/checkout/demoData.js";
import type { CheckoutLayout } from "$lib/checkout/layout.js";
import { SAMPLE_DAYS_LEFT, sampleSubscriptionFields } from "$lib/checkout/sampleSubscription.js";
import { demoTariffText } from "./checkoutDemoText";
import { DEV_MOCK } from "./devMock";
import { demoActiveCheckoutLayout } from "../mockApi/checkoutLayouts";

let tariffsDemoMode: string | null = null;
let layoutDemoKey: string | null | undefined;

function demoLanguage(): string {
  return String(DEV_MOCK.config.language || "ru");
}

/** The demo tariffs in the demo user's language (`?lang=` or the stored choice). */
export function applyCheckoutTariffsDemo(mode: string, language = demoLanguage()): void {
  tariffsDemoMode = mode;
  DEV_MOCK.data.settings.traffic_mode = false;
  if (mode === "checkout-tariffs-one") {
    DEV_MOCK.data.plans = demoCheckoutPlans(["base"], language).filter((plan) => plan.months === 1);
  } else {
    DEV_MOCK.data.plans = demoCheckoutPlans(null, language);
  }
  DEV_MOCK.data.payment_methods = demoCheckoutPaymentMethods(language);
  if (mode === "checkout-tariffs-renewal") {
    const standard = demoTariffText("standard", language);
    DEV_MOCK.data.subscription = {
      ...DEV_MOCK.data.subscription,
      ...sampleSubscriptionFields(SAMPLE_DAYS_LEFT, new Date(), language),
      active: true,
      status: "ACTIVE",
      tariff_key: "standard",
      tariff_name: standard.name,
      tariff_description: standard.description,
      billing_model: "period",
      traffic_limit_strategy: "MONTH",
    };
    DEV_MOCK.data.tariff_change_options = demoTariffChangeOptions(language);
  }
}

/**
 * Re-words the demo tariffs after the demo user switches language, as the
 * real `/api/me` answers in the new language. Only words change: prices,
 * the subscription and anything bought in the demo stay as they are.
 */
export function relocalizeCheckoutDemo(language: string): void {
  if (tariffsDemoMode) {
    const fresh = new Map(demoCheckoutPlans(null, language).map((plan) => [plan.id, plan]));
    DEV_MOCK.data.plans = DEV_MOCK.data.plans.map((plan) => {
      const text = fresh.get(String(plan.id));
      return text
        ? {
            ...plan,
            tariff_name: text.tariff_name,
            tariff_description: text.tariff_description,
            description: text.description,
            title: text.title,
            subtitle: text.subtitle,
          }
        : plan;
    });
    const names = new Map(demoCheckoutPaymentMethods(language).map((item) => [item.id, item]));
    DEV_MOCK.data.payment_methods = DEV_MOCK.data.payment_methods.map((item) => {
      const method = names.get(String(item.id));
      return method ? { ...item, name: method.name } : item;
    });
    if (tariffsDemoMode === "checkout-tariffs-renewal") {
      const key = String(DEV_MOCK.data.subscription?.tariff_key || "");
      if (DEMO_CHECKOUT_TARIFFS.some((tariff) => tariff.key === key)) {
        const text = demoTariffText(key, language);
        DEV_MOCK.data.subscription = {
          ...DEV_MOCK.data.subscription,
          tariff_name: text.name,
          tariff_description: text.description,
        };
      }
      DEV_MOCK.data.tariff_change_options = demoTariffChangeOptions(language);
    }
  }
  if (layoutDemoKey !== undefined) applyCheckoutLayoutDemo(layoutDemoKey, language);
}

/** Puts a built-in template (with the demo tariffs' art), or the one activated in the demo admin, into the demo config. */
export function applyCheckoutLayoutDemo(
  key: string | null | undefined,
  language = demoLanguage()
): void {
  layoutDemoKey = key ?? null;
  const value = String(key || "").trim();
  let layout: Record<string, unknown> | null;
  if (value.startsWith("{")) {
    try {
      const patch = JSON.parse(value) as Record<string, unknown>;
      const base = demoCheckoutLayout(String(patch.based_on || "showcase"), language) || {};
      // `"tariffs": {}` is a shop that has set nothing; anything in it lies over the
      // looks of the demo tariffs.
      const own = patch.tariffs as CheckoutLayout["tariffs"] | undefined;
      const bare = own && !Object.keys(own).length;
      const merged = {
        ...base,
        ...patch,
        tariffs: bare ? {} : looksOver((base as Partial<CheckoutLayout>).tariffs, own),
        key: String(patch.key || "demo"),
      } as CheckoutLayout;
      // As the server reads a draft: its own special style wins, without one the style
      // comes from the fields it sets over the base.
      layout = withWindowStyle(merged, patch as { special_style?: CheckoutSpecialStyle });
    } catch {
      layout = null;
    }
  } else if (value) {
    layout = demoCheckoutLayout(value.toLowerCase(), language);
  } else {
    // Without the parameter the demo Mini App follows the template activated
    // in the demo admin panel (kept in this browser's demo storage).
    layout = demoActiveCheckoutLayout() as Record<string, unknown> | null;
  }
  (DEV_MOCK.config as Record<string, unknown>).checkoutLayout = layout;
}

/** As the server sends it: the notice on its own and at the end of the description. */
export function applyCheckoutNoticeDemo(language = demoLanguage()): void {
  const notice = (language === "en" ? en : ru).checkout_partner_promo_exhausted;
  const settings = DEV_MOCK.data.settings;
  settings.subscription_purchase_notice = notice;
  settings.subscription_purchase_description = [settings.subscription_purchase_description, notice]
    .filter(Boolean)
    .join("\n\n");
}
