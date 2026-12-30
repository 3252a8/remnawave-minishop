/**
 * Demo tariffs for the checkout builder: four tariffs with pictures and
 * accents. Used by the docs demo (mock API) and by the admin live preview,
 * which must render without any request. Their words come in the language
 * the demo is shown in (`ru` unless told otherwise), the way a real shop's
 * `/api/me` sends tariff names already in the buyer's language.
 */
import { DEMO_TARIFF_ART } from "./demoArt.js";
import { builtinCheckoutLayout } from "./builtins.js";
import { SAMPLE_DAYS_LEFT, sampleEndText } from "./sampleSubscription.js";
import type { CheckoutLayout, CheckoutTariffAppearance } from "./layout.js";
import {
  DEMO_POPULAR_LABEL,
  demoPeriodTitle,
  demoTariffText,
  demoWord,
} from "../webapp/previewMock/checkoutDemoText.js";

type DemoTariff = {
  key: string;
  gb: number;
  devices: number;
  premiumGb?: number;
  prices: Array<[months: number, price: number]> | Array<[days: number, price: number, unit: "d"]>;
  isDefault?: boolean;
};

export const DEMO_CHECKOUT_TARIFFS: DemoTariff[] = [
  {
    key: "trial",
    gb: 25,
    devices: 1,
    prices: [[7, 49, "d"]],
  },
  {
    key: "base",
    gb: 50,
    devices: 1,
    prices: [
      [1, 120],
      [3, 340],
      [6, 640],
      [12, 1190],
    ],
  },
  {
    key: "standard",
    gb: 150,
    devices: 3,
    isDefault: true,
    prices: [
      [1, 190],
      [3, 550],
      [6, 990],
      [12, 1790],
    ],
  },
  {
    key: "premium",
    gb: 500,
    devices: 5,
    premiumGb: 50,
    prices: [
      [1, 380],
      [3, 1090],
      [6, 1990],
      [12, 3590],
    ],
  },
];

export type DemoCheckoutPlan = {
  id: string;
  tariff_key: string;
  tariff_name: string;
  tariff_description: string;
  description: string;
  billing_model: "period";
  months?: number;
  duration_days?: number;
  price: number;
  stars_price: number;
  currency: "RUB";
  title: string;
  subtitle: string;
  sale_mode: "subscription";
  monthly_gb: number;
  effective_hwid_device_limit: number;
  traffic_limit_strategy: "MONTH";
  premium_enabled: boolean;
  premium_monthly_gb: number | null;
  is_default_tariff: boolean;
};

/** Billing plans of the demo tariffs, in the shape `/api/me` sends. */
export function demoCheckoutPlans(
  keys?: readonly string[] | null,
  language = "ru"
): DemoCheckoutPlan[] {
  const tariffs = keys
    ? DEMO_CHECKOUT_TARIFFS.filter((tariff) => keys.includes(tariff.key))
    : DEMO_CHECKOUT_TARIFFS;
  return tariffs.flatMap((tariff) => {
    const text = demoTariffText(tariff.key, language);
    return tariff.prices.map((entry) => {
      const [amount, price, unit] = entry as [number, number, "d" | undefined];
      const days = unit === "d" ? amount : 0;
      const months = unit === "d" ? 0 : amount;
      return {
        id: `${tariff.key}:period:${days ? `${days}d` : months}`,
        tariff_key: tariff.key,
        tariff_name: text.name,
        tariff_description: text.description,
        description: text.description,
        billing_model: "period" as const,
        ...(days ? { duration_days: days } : { months }),
        price,
        stars_price: Math.round(price / 1.6),
        currency: "RUB" as const,
        title: text.name,
        subtitle: days
          ? demoPeriodTitle(days, "days", language)
          : demoPeriodTitle(months, "months", language),
        sale_mode: "subscription" as const,
        monthly_gb: tariff.gb,
        effective_hwid_device_limit: tariff.devices,
        traffic_limit_strategy: "MONTH" as const,
        premium_enabled: Boolean(tariff.premiumGb),
        premium_monthly_gb: tariff.premiumGb ?? null,
        is_default_tariff: Boolean(tariff.isDefault),
      };
    });
  });
}

/** Name of a demo tariff in the given language (the key for an unknown one). */
export function demoTariffName(key: string, language = "ru"): string {
  return demoTariffText(key, language).name;
}

/** Pictures, accents and corner marks of the demo tariffs. */
export function demoCheckoutAppearance(language = "ru"): Record<string, CheckoutTariffAppearance> {
  const corner = (key: string) => demoTariffText(key, language).corner;
  return {
    trial: { image: DEMO_TARIFF_ART.trial, accent: "#f5a524", corner: corner("trial") },
    base: { image: DEMO_TARIFF_ART.base, accent: "#5ab0ff", corner: corner("base") },
    standard: {
      image: DEMO_TARIFF_ART.standard,
      accent: "#19e68c",
      corner: corner("standard"),
      label: { ...DEMO_POPULAR_LABEL },
    },
    premium: { image: DEMO_TARIFF_ART.premium, accent: "#b18cff", corner: corner("premium") },
  };
}

type TariffLooks = Record<string, CheckoutTariffAppearance>;

/** What the owner set for a tariff lies over its demo look field by field. */
export function looksOver(looks: TariffLooks = {}, own: TariffLooks = {}): TariffLooks {
  const keys = new Set([...Object.keys(looks), ...Object.keys(own)]);
  return Object.fromEntries([...keys].map((key) => [key, { ...looks[key], ...own[key] }]));
}

/**
 * The looks a template gives the demo tariffs. Behind a whole window stand the
 * pictures of the set, which lead its colour, so the drawn cards, their colours and
 * the letters of their corners stay with the other templates.
 */
export function demoTariffLooks(
  { backdrop, tariffs }: Pick<CheckoutLayout, "backdrop"> & Partial<CheckoutLayout>,
  language = "ru"
): TariffLooks {
  const pictured = backdrop === "object" || backdrop === "picture";
  return looksOver(
    pictured
      ? { standard: { label: { ...DEMO_POPULAR_LABEL } } }
      : demoCheckoutAppearance(language),
    tariffs
  );
}

/**
 * A built-in template with the demo tariffs' pictures and colours, or null
 * for an unknown key.
 */
export function demoCheckoutLayout(key: string, language = "ru"): CheckoutLayout | null {
  const layout = builtinCheckoutLayout(key);
  if (!layout) return null;
  return { ...layout, tariffs: demoTariffLooks(layout, language) };
}

export type DemoCheckoutMethod = { id: string; name: string; icon: string };

/** Payment methods of the demo checkout. */
export function demoCheckoutPaymentMethods(language = "ru"): DemoCheckoutMethod[] {
  return [
    { id: "cloudpayments", name: "CloudPayments", icon: "CreditCard" },
    { id: "platega_sbp", name: demoWord("sbp", language), icon: "Smartphone" },
    { id: "stars", name: "Telegram Stars", icon: "Star" },
  ];
}

/** Tariff change targets for a demo customer on "standard". */
export function demoTariffChangeOptions(language = "ru") {
  const target = (key: string, price: number, paid: number, days: number) => {
    const tariff = DEMO_CHECKOUT_TARIFFS.find((item) => item.key === key)!;
    const text = demoTariffText(key, language);
    return {
      tariff_key: key,
      title: text.name,
      description: text.description,
      billing_model: "period",
      monthly_gb: tariff.gb,
      effective_hwid_device_limit: tariff.devices,
      premium_enabled: Boolean(tariff.premiumGb),
      premium_monthly_gb: tariff.premiumGb ?? null,
      traffic_limit_strategy: "MONTH",
      price,
      currency: "RUB",
      actions: [
        ...(paid > 0
          ? [
              {
                mode: "paid_diff",
                kind: "payment",
                title: demoWord("payDifference", language),
                price: paid,
                currency: "RUB",
              },
            ]
          : []),
        {
          mode: "recalc_days",
          kind: "free",
          title: demoWord("recalcDays", language),
          days_after: days,
          remaining_days: SAMPLE_DAYS_LEFT,
        },
      ],
    };
  };
  const current = demoTariffText("standard", language);
  return {
    ok: true,
    current: {
      tariff_key: "standard",
      title: current.name,
      description: current.description,
      billing_model: "period",
      monthly_gb: 150,
      effective_hwid_device_limit: 3,
      premium_enabled: false,
      traffic_limit_strategy: "MONTH",
      expires_at: sampleEndText(),
    },
    targets: [target("premium", 380, 114, 9), target("base", 120, 0, 28)],
  };
}
