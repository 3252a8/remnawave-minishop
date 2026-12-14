/**
 * View models of the checkout template blocks: what a tariff card or a period
 * shows. Prices come from the plans the server sent; nothing is recalculated
 * beyond the informational "from N per month" (or per gigabyte) captions.
 */
import type { CheckoutTariffAppearance, TariffCardFact } from "$lib/checkout/layout.js";
import { isTrafficPlan, localizedText, periodMonths } from "$lib/checkout/resolve.js";
import { checkoutUnitPrice } from "$lib/webapp/checkoutUnitPrice.js";
import { formatMoney, formatTrafficGb } from "$lib/webapp/formatters.js";
import { unitPluralBucket } from "$lib/webapp/plurals.js";
import { trafficUnitLabel } from "$lib/webapp/trafficUnit.svelte.js";
import {
  isStarsPaymentMethod,
  tariffLimitFacts,
  type TariffLimitFact,
} from "$lib/webapp/tariffs.js";
import type { PlanView, TariffView, Translate } from "$lib/webapp/types.js";

/** How often a traffic limit starts over; empty when it never does or the store does not say. */
type LimitPeriod = "month" | "week" | "day" | "";

/** A limit on a tariff's card. */
export type CheckoutTariffFact = TariffLimitFact & {
  period?: LimitPeriod;
  /** The customer chose add-ons: the limit is above the tariff's own. */
  grown?: boolean;
};

export type CheckoutTariffOption = {
  key: string;
  title: string;
  description: string;
  facts: CheckoutTariffFact[];
  /** "from 149 ₽" for the cheapest month or gigabyte, or the only price when there is one plan. */
  fromPrice: string;
  /** The caption after `fromPrice`: "per month", "per GB" or the plan length. */
  fromSuffix: string;
  plansCount: number;
  image: string;
  accent: string;
  label: string;
  corner: string;
};

function planTariffKey(plan: PlanView): string {
  return String(plan?.tariff_key || "").trim();
}

export function plansOfTariff(plans: readonly PlanView[], key: string): PlanView[] {
  return plans.filter((plan) => planTariffKey(plan) === key);
}

/** A plan's price in the currency of the method; a plan sold only for Stars is never "0 ₽". */
function planPrice(plan: PlanView, stars: boolean): { text: string; value: number } {
  const starsPrice = Number(plan.stars_price || 0);
  const money = Number(plan.price || 0);
  if (starsPrice > 0 && (stars || !(money > 0))) {
    return { text: `${starsPrice} ⭐`, value: starsPrice };
  }
  return { text: formatMoney(money, String(plan.currency || "RUB")), value: money };
}

/**
 * The method whose currency a price is written in. A plan sold only for Stars
 * has no money price, and "0 ₽" would promise it for free while the customer
 * has another method chosen or cannot pay with Stars here.
 */
export function priceMethod(plan: PlanView | null | undefined, method: string): string {
  const starsOnly = !(Number(plan?.price) > 0) && Number(plan?.stars_price) > 0;
  return starsOnly && !isStarsPaymentMethod(method) ? "stars" : method;
}

/** A price per month or gigabyte as the cards write it. */
export function unitPriceText(plan: PlanView, stars: boolean): string {
  return planPrice(plan, stars).text;
}

/** The "from ..." line of a tariff card, counted like the prices under its periods. */
function tariffFromPrice(
  own: readonly PlanView[],
  method: string,
  t: Translate
): { fromPrice: string; fromSuffix: string } {
  if (!own.length) return { fromPrice: "", fromSuffix: "" };
  const stars = isStarsPaymentMethod(method);
  if (own.length === 1) {
    return { fromPrice: planPrice(own[0], stars).text, fromSuffix: String(own[0].subtitle || "") };
  }
  // Prices in one currency are comparable: Stars-only plans wait for a tariff without money prices.
  const money = own.filter((plan) => Number(plan.price || 0) > 0);
  const comparable = stars || !money.length ? own : money;
  const cheapest = <T extends PlanView>(items: readonly T[]) =>
    items.reduce((min, item) =>
      planPrice(item, stars).value < planPrice(min, stars).value ? item : min
    );
  const traffic = isTrafficPlan(own[0]);
  const units = comparable
    .map((plan) => checkoutUnitPrice(plan, plan, traffic, stars || !money.length))
    .filter((plan): plan is PlanView => plan !== null);
  if (units.length) {
    const unit = wholeUnitPlan(cheapest(units)) as PlanView;
    return {
      fromPrice: t("wa_co_from_price", { price: planPrice(unit, stars).text }),
      fromSuffix: t(traffic ? "wa_co_per_gb" : "wa_co_per_month"),
    };
  }
  // Periods shorter than a month have no monthly price: name the cheapest of them.
  const plan = cheapest(comparable);
  return {
    fromPrice: t("wa_co_from_price", { price: planPrice(plan, stars).text }),
    fromSuffix: String(plan.subtitle || ""),
  };
}

function limitPeriod(strategy: unknown): LimitPeriod {
  const value = String(strategy || "").toUpperCase();
  return (["month", "week", "day"] as const).find((key) => value.includes(key.toUpperCase())) || "";
}

/** Those of a tariff's limits that the owner shows on its card. */
export function shownFacts<Fact extends TariffLimitFact>(
  facts: readonly Fact[],
  show: readonly TariffCardFact[]
): Fact[] {
  return facts.filter((fact) =>
    show.includes(fact.kind === "premium_traffic" ? "premium" : fact.kind)
  );
}

/** The limits a tariff is sold with, for its card. */
export function tariffCardFacts(tariff: TariffView, t: Translate): CheckoutTariffFact[] {
  const traffic = tariff.traffic_limit_strategy;
  const premium = tariff.premium_traffic_limit_strategy || traffic;
  return tariffLimitFacts(tariff, { t })
    .filter((fact) => fact.known && !fact.unavailable)
    .map((fact) =>
      fact.kind === "devices"
        ? fact
        : { ...fact, period: limitPeriod(fact.kind === "traffic" ? traffic : premium) }
    );
}

const FACT_ORDER = ["devices", "traffic", "premium_traffic"] as const;

/**
 * The options with the limits chosen right now on the selected one: a card
 * grows together with the add-ons bought with its tariff. A limit the tariff
 * does not include at all (premium traffic sold only as an add-on) appears with
 * the add-on: it is paid for, so it has a name.
 */
export function withChosenLimits(
  options: readonly CheckoutTariffOption[],
  key: string,
  chosen: readonly TariffLimitFact[]
): CheckoutTariffOption[] {
  return options.map((option) => {
    if (option.key !== key || !chosen.length) return option;
    const facts = FACT_ORDER.flatMap((kind): CheckoutTariffFact[] => {
      const fact = option.facts.find((item) => item.kind === kind);
      const now = chosen.find((item) => item.kind === kind && item.known && !item.unavailable);
      if (!fact) return now && Number(now.units) > 0 ? [{ ...now, grown: true }] : [];
      if (!now || fact.unlimited || !(Number(now.units) > Number(fact.units))) return [fact];
      return [{ ...fact, units: now.units, valueText: now.valueText, grown: true }];
    });
    return { ...option, facts };
  });
}

export function buildTariffOptions(
  tariffs: readonly TariffView[],
  plans: readonly PlanView[],
  appearance: Record<string, CheckoutTariffAppearance>,
  t: Translate,
  lang: string,
  method = ""
): CheckoutTariffOption[] {
  return tariffs.map((tariff) => {
    const own = plansOfTariff(plans, tariff.key);
    const look = appearance[tariff.key] || {};
    return {
      key: tariff.key,
      title: tariff.title,
      description: String(tariff.description || "").trim(),
      facts: tariffCardFacts(tariff, t),
      ...tariffFromPrice(own, method, t),
      plansCount: own.length,
      image: look.image || "",
      accent: look.accent || "",
      label: localizedText(look.label, lang),
      corner: look.corner || "",
    };
  });
}

/**
 * A per-month price for template views: whole currency units from 100 up
 * (147 ₽ rather than 147.12 ₽). Stars stay whole anyway.
 */
export function wholeUnitPlan(plan: PlanView | null): PlanView | null {
  if (!plan) return plan;
  const price = Number(plan.price || 0);
  return price >= 100 ? { ...plan, price: Math.round(price) } : plan;
}

/** The value of a fact for a card: "150 GB", "3 devices", "Unlimited". */
export function tariffFactText(fact: TariffLimitFact, t: Translate, lang: string): string {
  if (fact.valueText) return fact.valueText;
  if (fact.kind === "devices") {
    if (fact.unlimited) return t("wa_co_devices_unlimited");
    return t(`wa_co_devices_${unitPluralBucket(fact.units, lang)}`, { count: fact.units });
  }
  if (fact.unlimited) return t("wa_co_traffic_unlimited");
  return `${formatTrafficGb(fact.units)}`;
}

function perPeriod(value: string, period: LimitPeriod | undefined, t: Translate): string {
  return period ? t(`wa_co_per_${period}_value`, { value }) : value;
}

/**
 * The same with how often it starts over, for a line of limits: "3 devices",
 * "150 GB a month". Premium traffic is named, or it would read as the plain one.
 */
export function tariffFactLine(fact: CheckoutTariffFact, t: Translate, lang: string): string {
  const value = tariffFactText(fact, t, lang);
  // The amount stays in one piece: "50 GB" never breaks between the lines.
  if (fact.kind === "premium_traffic") return `${fact.label}: ${value.replace(/ /g, "\u00a0")}`;
  return fact.unlimited ? value : perPeriod(value, fact.period, t);
}

/** A fact as a big number with its words under it: "150" over "GB a month". */
export function tariffFigure(
  fact: CheckoutTariffFact,
  t: Translate,
  lang: string
): { value: string; units: number | null; words: string } {
  if (fact.unlimited) return { value: "∞", units: null, words: tariffFactText(fact, t, lang) };
  if (fact.valueText) return { value: fact.valueText, units: null, words: fact.label };
  const units = Number(fact.units || 0);
  const words =
    fact.kind === "devices"
      ? t(`wa_co_devices_word_${unitPluralBucket(units, lang)}`)
      : perPeriod(trafficUnitLabel(), fact.period, t);
  return { value: formatTrafficGb(units).replace(/\s.*$/, ""), units, words };
}

/**
 * The same number with its unit, as a poster writes it: "150 GB" over "a month".
 * Premium traffic is named there, or it would read as the plain one.
 */
export function tariffPosterFigure(
  fact: CheckoutTariffFact,
  t: Translate,
  lang: string
): { value: string; units: number | null; unit: string; words: string } {
  const figure = tariffFigure(fact, t, lang);
  const premium = fact.kind === "premium_traffic";
  if (fact.kind === "devices") return { ...figure, unit: "" };
  if (figure.units === null)
    return { ...figure, unit: "", words: premium ? fact.label : figure.words };
  return {
    value: `${figure.value} ${trafficUnitLabel()}`,
    units: figure.units,
    unit: ` ${trafficUnitLabel()}`,
    words: premium ? fact.label : perPeriod("", fact.period, t).trim() || t("wa_co_result_traffic"),
  };
}

/** Short caption of a period for compact switches: "1 mo.", "1 yr", "7 d.", "50 GB". */
export function periodShortLabel(plan: PlanView, t: Translate, lang = "ru"): string {
  if (isTrafficPlan(plan)) return formatTrafficGb(plan.traffic_gb || plan.months);
  const years = (count: number) => t(`wa_co_years_${unitPluralBucket(count, lang)}`, { count });
  const months = Number(plan?.months || 0);
  if (months > 0) {
    if (months % 12 === 0) return years(months / 12);
    return t("wa_co_months_short", { count: months });
  }
  const days = Number(plan?.duration_days || 0);
  if (days > 0) {
    const derived = periodMonths(plan);
    if (Number.isInteger(derived) && derived > 0) {
      return derived % 12 === 0 ? years(derived / 12) : t("wa_co_months_short", { count: derived });
    }
    return t("wa_co_days_short", { count: days });
  }
  const gb = Number(plan?.traffic_gb || 0);
  if (gb > 0) return formatTrafficGb(gb);
  return String(plan?.subtitle || plan?.title || "");
}

/** How light a #rrggbb colour is, 0 to 1 (WCAG relative luminance), or null for anything else. */
function luminance(hex: string): number | null {
  const match = /^#([0-9a-f]{6})$/i.exec(String(hex || "").trim());
  if (!match) return null;
  const channel = (offset: number) => {
    const value = parseInt(match[1].slice(offset, offset + 2), 16) / 255;
    return value <= 0.03928 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * channel(0) + 0.7152 * channel(2) + 0.0722 * channel(4);
}

/**
 * Where a tariff's accent is readable as text just as it is: a light one on
 * dark themes, a dark one on light themes. Anywhere else the styles mix it with
 * the text colour (`--co-ink-mix`).
 */
export function accentTone(hex: string): "light" | "dark" | undefined {
  const value = luminance(hex);
  if (value === null) return undefined;
  return value >= 0.3 ? "light" : value <= 0.15 ? "dark" : undefined;
}

/**
 * A tariff's colour as it is drawn in a window of this tone: black on a dark window
 * and white on a light one would hide the card, its letter and its price, so they
 * are moved to a grey. Any other colour stays the owner's.
 */
export function visibleAccent(hex: string, tone: "light" | "dark"): string {
  const value = luminance(hex);
  if (value === null) return hex;
  if (tone === "dark" && value < 0.03) return "#8f9aa3";
  if (tone === "light" && value > 0.82) return "#6b7680";
  return hex;
}

/**
 * Text colour on a tariff's accent (the pay button, the selected switch):
 * dark ink on light accents, white on dark ones. The theme's own
 * `--accent-contrast` only fits the theme's accent.
 */
export function accentInk(hex: string): string {
  const value = luminance(hex);
  if (value === null) return "";
  // The ink with the higher contrast ratio against the accent.
  return (value + 0.05) / 0.05 >= 1.05 / (value + 0.05) ? "#03100a" : "#ffffff";
}
