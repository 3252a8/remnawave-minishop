/**
 * Special customers and tariffs of the checkout demo, for checks and
 * screenshots: `?checkout_case=hwid-renewal,locked-method` on top of any
 * `?mock=checkout-tariffs*`. Payloads have the shape the server sends.
 */
import { DEMO_CHECKOUT_FREE_CODE, DEMO_CHECKOUT_PROMO_CODE } from "./checkoutDemo";
import {
  SAMPLE_DAYS_LEFT,
  sampleEndText,
  sampleSubscriptionFields,
} from "$lib/checkout/sampleSubscription";
import { billingDurationDays } from "../subscriptionPeriods";
import { CHECKOUT_SCREEN_CASES } from "./checkoutScreenCases";
import { DEV_MOCK } from "./devMock";

type DemoPlan = Record<string, unknown>;

const GB = 1024 ** 3;

function months(plan: DemoPlan): number {
  return Number(plan.months || 0) || Number(plan.duration_days || 0) / 30;
}

function changePlans(change: (plan: DemoPlan) => DemoPlan, key = ""): void {
  DEV_MOCK.data.plans = DEV_MOCK.data.plans.map((plan) =>
    !key || plan.tariff_key === key ? { ...plan, ...change(plan) } : plan
  ) as typeof DEV_MOCK.data.plans;
}

function changeSubscription(patch: Record<string, unknown>): void {
  DEV_MOCK.data.subscription = { ...DEV_MOCK.data.subscription, ...patch };
}

/** "50 GB" of a traffic tariff: the server repeats the gigabytes in `months`. */
function trafficPlan(gb: number, price: number, stars: number): DemoPlan {
  return {
    id: `packages:traffic:${gb}`,
    tariff_key: "packages",
    tariff_name: "Пакеты",
    description: "Трафик без срока",
    billing_model: "traffic",
    sale_mode: "traffic_package",
    months: gb,
    traffic_gb: gb,
    price,
    stars_price: stars,
    currency: "RUB",
    title: "Пакеты",
    subtitle: `${gb} ГБ`,
    monthly_gb: null,
    traffic_limit_strategy: "NO_RESET",
  };
}

/** "Standard" keeps only the periods of these lengths, in months. */
function keepPeriods(lengths: readonly number[]): void {
  DEV_MOCK.data.plans = DEV_MOCK.data.plans.filter(
    (plan) => plan.tariff_key !== "standard" || lengths.includes(months(plan))
  ) as typeof DEV_MOCK.data.plans;
}

/** A store without tariffs: its plans have a name and a price, and nothing else. */
function sellPlainPlans(plans: DemoPlan[]): void {
  DEV_MOCK.data.plans = plans.map((plan) => ({
    ...plan,
    id: `plain:${plan.months}`,
    currency: "RUB",
    stars_price: Math.round(Number(plan.price) / 1.6),
  })) as unknown as typeof DEV_MOCK.data.plans;
}

/** "Standard" again and again under other names, for a store with many tariffs. */
function repeatStandard(names: readonly string[]): void {
  const own = DEV_MOCK.data.plans.filter((plan) => plan.tariff_key === "standard");
  const more = names.flatMap((name, index) =>
    own.map((plan) => ({
      ...plan,
      id: `extra-${index}:${plan.id}`,
      tariff_key: `extra-${index}`,
      tariff_name: name,
      title: name,
      is_default_tariff: false,
    }))
  );
  DEV_MOCK.data.plans = [...DEV_MOCK.data.plans, ...more] as typeof DEV_MOCK.data.plans;
}

const CASES: Record<string, () => void> = {
  ...CHECKOUT_SCREEN_CASES,
  /** Two extra devices that can be renewed together with the subscription. */
  "hwid-renewal": () => {
    const today = new Date();
    const from = sampleEndText(0, today);
    changeSubscription({ extra_hwid_devices: 2, extra_hwid_devices_valid_until_text: from });
    changePlans((plan) => {
      const days = billingDurationDays(plan);
      if (!days || plan.billing_model === "traffic") return {};
      return {
        hwid_renewal: {
          available: true,
          device_count: 2,
          price: 120 * Math.max(1, months(plan)),
          stars_price: 75 * Math.max(1, months(plan)),
          currency: "RUB",
          valid_from_text: from,
          valid_until_text: sampleEndText(days, today),
        },
      };
    });
  },
  /** The demo customer renews "Basic", the only tariff of the store. */
  renewing: () =>
    changeSubscription({
      active: true,
      status: "ACTIVE",
      tariff_key: "base",
      billing_model: "period",
      ...sampleSubscriptionFields(SAMPLE_DAYS_LEFT, new Date(), DEV_MOCK.config.language),
    }),
  /** A customer who already pays for more premium traffic than the tariff includes. */
  "paid-limit": () => {
    changePlans(
      (plan) => ({
        premium_title: "LTE",
        premium_enabled: true,
        shop_premium_enabled: true,
        premium_monthly_gb: 50,
        checkout_addons_unavailable_payment_method_ids: ["platega_sbp"],
        checkout_addons: {
          premium_traffic: {
            kind: "premium_traffic",
            base_units: 50,
            max_total_units: 150,
            initial_units: 100,
            options: [0, 1, 2].map((step) => ({
              extra_units: step * 50,
              total_units: 50 + step * 50,
              price: step * 90 * Math.max(1, months(plan)),
              stars_price: step * 56 * Math.max(1, months(plan)),
            })),
          },
        },
      }),
      "standard"
    );
    changeSubscription({ premium_baseline_bytes: 100 * GB });
  },
  /** "Standard" includes no premium traffic; this customer pays for 50 GB of it. */
  "premium-addon": () =>
    changePlans(
      (plan) => ({
        premium_title: "LTE",
        premium_enabled: true,
        shop_premium_enabled: true,
        premium_monthly_gb: 0,
        checkout_addons: {
          premium_traffic: {
            kind: "premium_traffic",
            base_units: 0,
            max_total_units: 100,
            initial_units: 50,
            options: [0, 1, 2].map((step) => ({
              extra_units: step * 50,
              total_units: step * 50,
              price: step * 90 * Math.max(1, months(plan)),
              stars_price: step * 56 * Math.max(1, months(plan)),
            })),
          },
        },
      }),
      "standard"
    ),
  /** A store that sells periods without tariffs. */
  "no-tariffs": () =>
    sellPlainPlans([
      { months: 1, duration_days: 30, price: 190, sale_mode: "subscription", title: "1 месяц" },
      { months: 12, duration_days: 365, price: 1690, sale_mode: "subscription", title: "1 год" },
    ]),
  /** A store that sells gigabytes without tariffs. */
  "no-tariff-packages": () => {
    DEV_MOCK.data.settings.traffic_mode = true;
    sellPlainPlans([
      { months: 50, traffic_gb: 50, price: 250, sale_mode: "traffic", title: "50 ГБ" },
      { months: 200, traffic_gb: 200, price: 700, sale_mode: "traffic", title: "200 ГБ" },
    ]);
  },
  /** A tariff sold in gigabytes next to the ones sold in months. */
  traffic: () => {
    DEV_MOCK.data.plans = [
      trafficPlan(50, 250, 156),
      trafficPlan(200, 700, 437),
      trafficPlan(500, 1500, 937),
      ...DEV_MOCK.data.plans,
    ] as typeof DEV_MOCK.data.plans;
  },
  /** "Basic" costs only Telegram Stars. */
  "stars-only": () =>
    changePlans(() => ({ price: 0, available_payment_method_ids: ["stars"] }), "base"),
  /** An active trial in a store that starts the paid period from the payment. */
  trial: () =>
    changeSubscription({
      active: true,
      status: "TRIAL",
      provider: "trial",
      tariff_key: "standard",
      billing_model: "period",
      ...sampleSubscriptionFields(5, new Date(), DEV_MOCK.config.language),
      trial_days_strategy: "start_from_payment",
    }),
  /** The customer last paid for six months of "Premium". */
  "last-paid": () =>
    changeSubscription({ last_paid_tariff_key: "premium", last_paid_duration_days: 180 }),
  /** The first payment method needs a bigger amount. */
  "locked-method": () => {
    const [first, ...rest] = DEV_MOCK.data.payment_methods;
    DEV_MOCK.data.payment_methods = [...rest, { ...first, min_amount: 5000, min_currency: "RUB" }];
  },
  /** Six methods: one needs a bigger amount than a month costs, one takes no balance. */
  "many-methods": () => {
    DEV_MOCK.data.payment_methods = [
      ...DEV_MOCK.data.payment_methods,
      {
        id: "bank",
        name: "Банковский перевод",
        icon: "Landmark",
        min_amount: 500,
        min_currency: "RUB",
      },
      { id: "crypto", name: "Криптовалюта", icon: "Bitcoin", balance_supported: false },
      { id: "wallet", name: "ЮMoney", icon: "CreditCard" },
    ] as typeof DEV_MOCK.data.payment_methods;
  },
  /** A personal promo code the server suggests and the window applies by itself. */
  "suggested-promo": () => {
    (DEV_MOCK.data as Record<string, unknown>).suggested_promo_code = DEMO_CHECKOUT_PROMO_CODE;
  },
  /** Nine tariffs in the store. */
  "nine-tariffs": () => repeatStandard(["Дом", "Офис", "Игры", "Видео", "Семья"]),
  /** Names that do not fit one line. */
  "long-names": () =>
    changePlans(
      () => ({
        tariff_name: "Безлимитный семейный расширенный",
        title: "Безлимитный семейный расширенный",
      }),
      "standard"
    ),
  /** No tariff has a description. */
  "no-description": () => changePlans(() => ({ description: "", tariff_description: "" })),
  /** "Standard" is sold for a month and a year only. */
  "two-periods": () => keepPeriods([1, 12]),
  /** "Standard" in seven lengths, cheaper a month the longer it is. */
  "seven-periods": () => {
    const [plan] = DEV_MOCK.data.plans.filter((item) => item.tariff_key === "standard");
    const lengths = [1, 2, 3, 4, 6, 9, 12];
    const extra = lengths.map((count) => ({
      ...plan,
      id: `standard:period:${count}`,
      months: count,
      price: Math.round(190 * count * (1 - (count - 1) * 0.018)),
      stars_price: Math.round(119 * count * (1 - (count - 1) * 0.018)),
      subtitle: `${count} мес.`,
    }));
    DEV_MOCK.data.plans = [
      ...DEV_MOCK.data.plans.filter((item) => item.tariff_key !== "standard"),
      ...extra,
    ] as typeof DEV_MOCK.data.plans;
  },
  /** The subscription's tariff is no longer sold: a renewal chooses another one. */
  "retired-tariff": () =>
    changeSubscription({ active: true, tariff_key: "retired", tariff_name: "Прежний" }),
  /** A subscription without an end. */
  endless: () => changeSubscription({ end_date: "2099-12-31T00:00:00Z" }),
  /** "Premium" without any limits. */
  unlimited: () =>
    changePlans(() => ({ monthly_gb: 0, effective_hwid_device_limit: 0 }), "premium"),
  /** A catalog that repeats itself: the first method and the first plan come twice. */
  repeats: () => {
    const { payment_methods, plans } = DEV_MOCK.data;
    DEV_MOCK.data.payment_methods = [...payment_methods, { ...payment_methods[0] }];
    DEV_MOCK.data.plans = [...plans, ...plans.map((plan) => ({ ...plan }))] as typeof plans;
  },
  /** A promo code that takes the whole price off. */
  "free-promo": () => {
    (DEV_MOCK.data as Record<string, unknown>).suggested_promo_code = DEMO_CHECKOUT_FREE_CODE;
  },
  /** A tariff change with one target that cannot be reached. */
  "no-change-actions": () => {
    const options = DEV_MOCK.data.tariff_change_options as
      { targets?: Record<string, unknown>[] } | undefined;
    if (!options?.targets) return;
    DEV_MOCK.data.tariff_change_options = {
      ...options,
      targets: options.targets.map((target, index) =>
        index ? { ...target, actions: [] } : target
      ),
    } as typeof DEV_MOCK.data.tariff_change_options;
  },
};

const checkoutCases = Object.entries(CASES);

/** Applies the named cases in order; unknown names are ignored. */
export function applyCheckoutCases(value: string | null | undefined): void {
  for (const part of String(value || "").split(",")) {
    const name = part.trim();
    for (const [key, applyCase] of checkoutCases) {
      if (key !== name) continue;
      applyCase();
      break;
    }
  }
}
