/**
 * The shop's own tariffs for the editor's live preview.
 *
 * The admin editor already holds the tariff catalog (the admin tariffs store),
 * so the preview draws the tariffs an owner actually sells, with the pictures
 * and colours set for their keys, and needs no request. Only enabled tariffs
 * billed by period with at least one priced period are shown, as the Mini App
 * sells them. An empty or not yet loaded catalog gives nothing here: the
 * preview then falls back to the demo tariffs.
 */
import type { TariffAppearance } from "./tariffAppearance.svelte";
import type { components } from "$lib/api/openapi.generated.js";
import { daysToLegacyMonths, legacyMonthsToDays } from "$lib/webapp/subscriptionPeriods.js";
import { demoWord } from "$lib/webapp/previewMock/checkoutDemoText.js";
import { localizedText } from "./resolve.js";
import { SAMPLE_DAYS_LEFT, sampleEndText } from "./sampleSubscription.js";

export type ShopTariff = components["schemas"]["Tariff"];

/** What the editor passes: the catalog's tariffs, its currency and default tariff. */
export type CheckoutPreviewTariffs = {
  tariffs: readonly ShopTariff[];
  currency: string;
  defaultTariff?: string | null;
};

/** One period of a shop tariff in the shape `/api/me` sends plans. */
export type CheckoutPreviewPlan = {
  id: string;
  tariff_key: string;
  tariff_name: string;
  tariff_description: string;
  description: string;
  billing_model: "period";
  tariff_appearance?: TariffAppearance;
  duration_days: number;
  months?: number;
  price: number;
  stars_price: number;
  currency: string;
  title: string;
  subtitle: string;
  sale_mode: "subscription";
  monthly_gb: number | null;
  effective_hwid_device_limit: number | null;
  traffic_limit_strategy: string | null;
  premium_enabled: boolean;
  premium_monthly_gb: number | null;
  premium_unlimited: boolean;
  is_default_tariff: boolean;
};

export type CheckoutPreviewDevicePackage = { count: number; price: number; bonus: number };

type Prices = Record<string, number>;

function numberOrNull(value: unknown): number | null {
  const number = Number(value);
  return value !== null && value !== undefined && Number.isFinite(number) ? number : null;
}

function currencyKey(source: CheckoutPreviewTariffs): string {
  return String(source.currency || "rub").toLowerCase();
}

function tariffName(tariff: ShopTariff, language: string): string {
  return localizedText(tariff.names, language) || tariff.key;
}

function tariffDescription(tariff: ShopTariff, language: string): string {
  return localizedText(tariff.descriptions, language);
}

function premiumEnabled(tariff: ShopTariff): boolean {
  return Boolean(tariff.premium_unlimited) || Number(tariff.premium_monthly_gb || 0) > 0;
}

/** Prices of a tariff in the catalog currency, as the tariff editor reads them. */
function tariffPrices(tariff: ShopTariff, currency: string): Prices {
  const own = (tariff.prices || {})[currency] || {};
  return currency === "rub" ? { ...own, ...(tariff.prices_rub || {}) } : { ...own };
}

/** The enabled periods of a tariff that have a price, shortest first. */
function pricedPeriods(tariff: ShopTariff, currency: string) {
  const prices = tariffPrices(tariff, currency);
  const stars = tariff.prices_stars || {};
  const byDays = tariff.period_unit === "day";
  const periods = tariff.enabled_periods?.length
    ? tariff.enabled_periods
    : Object.keys(prices).map(Number);
  const out: Array<{ days: number; price: number; stars: number }> = [];
  for (const period of periods) {
    const price = numberOrNull(prices[String(period)]);
    const days = byDays ? Number(period) : legacyMonthsToDays(period);
    if (price === null || price < 0 || !days || days <= 0) continue;
    if (out.some((item) => item.days === days)) continue;
    out.push({ days, price, stars: Number(stars[String(period)] || 0) });
  }
  return out.sort((a, b) => a.days - b.days);
}

/** Enabled tariffs billed by period that can be bought: the ones the preview shows. */
function sellableTariffs(source: CheckoutPreviewTariffs | null | undefined): ShopTariff[] {
  if (!source?.tariffs?.length) return [];
  const currency = currencyKey(source);
  return source.tariffs.filter(
    (tariff) =>
      Boolean(tariff?.key) &&
      tariff.enabled !== false &&
      (tariff.billing_model || "period") === "period" &&
      pricedPeriods(tariff, currency).length > 0
  );
}

/** The tariff a customer starts with (and renews in the preview). */
export function previewDefaultTariff(source: CheckoutPreviewTariffs | null | undefined): string {
  const tariffs = sellableTariffs(source);
  const preferred = String(source?.defaultTariff || "");
  return (tariffs.find((tariff) => tariff.key === preferred) || tariffs[0])?.key || "";
}

/** Billing plans of the shop's tariffs, worded in the preview language. */
export function previewCheckoutPlans(
  source: CheckoutPreviewTariffs | null | undefined,
  language = "ru"
): CheckoutPreviewPlan[] {
  if (!source) return [];
  const currency = currencyKey(source);
  const defaultKey = previewDefaultTariff(source);
  return sellableTariffs(source).flatMap((tariff) => {
    const name = tariffName(tariff, language);
    const description = tariffDescription(tariff, language);
    const appearance = shopTariffAppearance(tariff);
    return pricedPeriods(tariff, currency).map(({ days, price, stars }) => {
      const months = daysToLegacyMonths(days);
      return {
        id: `${tariff.key}:period:${days}d`,
        tariff_key: tariff.key,
        tariff_name: name,
        tariff_description: description,
        description,
        billing_model: "period" as const,
        duration_days: days,
        ...(months ? { months } : {}),
        price,
        stars_price: stars,
        currency: currency.toUpperCase(),
        title: name,
        subtitle: "",
        sale_mode: "subscription" as const,
        monthly_gb: numberOrNull(tariff.monthly_gb),
        effective_hwid_device_limit: numberOrNull(tariff.hwid_device_limit),
        traffic_limit_strategy: tariff.traffic_limit_strategy || null,
        premium_enabled: premiumEnabled(tariff),
        premium_monthly_gb: numberOrNull(tariff.premium_monthly_gb),
        premium_unlimited: Boolean(tariff.premium_unlimited),
        is_default_tariff: tariff.key === defaultKey,
        ...(appearance ? { tariff_appearance: appearance } : {}),
      };
    });
  });
}

/** A tariff's own look as `tariffs.json` keeps it: only what is set, of the right kind. */
export function shopTariffAppearance(tariff: { appearance?: unknown }): TariffAppearance | null {
  const source = tariff.appearance;
  if (!source || typeof source !== "object") return null;
  const raw = source as Record<string, unknown>;
  const look: TariffAppearance = {};
  for (const field of ["accent", "picture", "figure", "corner"] as const) {
    const value = raw[field];
    if (typeof value === "string" && value) look[field] = value;
  }
  if (raw.label && typeof raw.label === "object") {
    const label = Object.fromEntries(
      Object.entries(raw.label).filter(
        (entry): entry is [string, string] => typeof entry[1] === "string" && Boolean(entry[1])
      )
    );
    if (Object.keys(label).length) look.label = label;
  }
  return Object.keys(look).length ? look : null;
}

function tariffFacts(tariff: ShopTariff, language: string) {
  return {
    tariff_key: tariff.key,
    title: tariffName(tariff, language),
    description: tariffDescription(tariff, language),
    billing_model: "period",
    monthly_gb: numberOrNull(tariff.monthly_gb),
    effective_hwid_device_limit: numberOrNull(tariff.hwid_device_limit),
    premium_enabled: premiumEnabled(tariff),
    premium_monthly_gb: numberOrNull(tariff.premium_monthly_gb),
    premium_unlimited: Boolean(tariff.premium_unlimited),
    traffic_limit_strategy: tariff.traffic_limit_strategy || "MONTH",
  };
}

/**
 * A tariff change for a customer on the default tariff with 18 days left:
 * every other shop tariff is a target. A dearer one offers to pay the
 * difference for those days or to recalculate them; a cheaper one only
 * recalculates. Null when the shop has a single tariff.
 */
export function previewTariffChangeOptions(
  source: CheckoutPreviewTariffs | null | undefined,
  language = "ru"
) {
  const tariffs = sellableTariffs(source);
  const currentKey = previewDefaultTariff(source);
  const current = tariffs.find((tariff) => tariff.key === currentKey);
  if (!source || !current || tariffs.length < 2) return null;
  const currency = currencyKey(source);
  const REMAINING = SAMPLE_DAYS_LEFT;
  const daily = (tariff: ShopTariff) => {
    const first = pricedPeriods(tariff, currency)[0];
    return first.price / first.days;
  };
  const currentDaily = daily(current);
  const targets = tariffs
    .filter((tariff) => tariff.key !== currentKey)
    .map((tariff) => {
      const targetDaily = daily(tariff);
      const paid = Math.round((targetDaily - currentDaily) * REMAINING);
      const first = pricedPeriods(tariff, currency)[0];
      return {
        ...tariffFacts(tariff, language),
        price: first.price,
        currency: currency.toUpperCase(),
        actions: [
          ...(paid > 0
            ? [
                {
                  mode: "paid_diff",
                  kind: "payment",
                  title: demoWord("payDifference", language),
                  price: paid,
                  currency: currency.toUpperCase(),
                },
              ]
            : []),
          {
            mode: "recalc_days",
            kind: "free",
            title: demoWord("recalcDays", language),
            days_after: Math.max(1, Math.round((REMAINING * currentDaily) / (targetDaily || 1))),
            remaining_days: REMAINING,
          },
        ],
      };
    });
  return {
    ok: true,
    current: { ...tariffFacts(current, language), expires_at: sampleEndText() },
    targets,
  };
}

/** Device packages of a shop tariff in the catalog currency, smallest first. */
export function previewDevicePackages(
  source: CheckoutPreviewTariffs | null | undefined,
  tariffKey: string
): CheckoutPreviewDevicePackage[] {
  const tariff = sellableTariffs(source).find((item) => item.key === tariffKey);
  if (!source || !tariff) return [];
  const packages = (tariff.hwid_device_packages || {})[currencyKey(source)] || [];
  return packages
    .filter((item) => Number(item.count) > 0 && Number.isFinite(Number(item.price)))
    .map((item) => ({
      count: Number(item.count),
      price: Number(item.price),
      bonus: Number(item.traffic_bonus_gb || 0),
    }))
    .sort((a, b) => a.count - b.count);
}

/** Name of a shop tariff in the preview language, or "" when it is not sold. */
export function previewTariffName(
  source: CheckoutPreviewTariffs | null | undefined,
  key: string,
  language = "ru"
): string {
  const tariff = sellableTariffs(source).find((item) => item.key === key);
  return tariff ? tariffName(tariff, language) : "";
}
