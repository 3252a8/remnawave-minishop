/**
 * `?checkout_case=` customers of the tariff change and add-on windows, with the
 * payloads the server sends for them (see checkoutCases.ts).
 */
import { SAMPLE_DAYS_LEFT, sampleEndText } from "$lib/checkout/sampleSubscription";
import { currentDemoBalance } from "../mockApi/balance";
import { DEV_MOCK } from "./devMock";

type Payload = Record<string, unknown>;

const PERIOD = {
  billing_model: "period",
  traffic_limit_strategy: "MONTH",
  premium_enabled: false,
};

function changeOptions(change: (options: Payload, targets: Payload[]) => Payload): void {
  const options = (DEV_MOCK.data.tariff_change_options || {}) as Payload;
  DEV_MOCK.data.tariff_change_options = {
    ...options,
    ...change(options, (options.targets as Payload[]) || []),
  } as typeof DEV_MOCK.data.tariff_change_options;
}

function payment(mode: string, price: number, rest: Payload = {}): Payload {
  return { mode, kind: "payment", title: mode, price, currency: "RUB", ...rest };
}

function recalc(days: number, remaining = SAMPLE_DAYS_LEFT): Payload {
  return {
    mode: "recalc_days",
    kind: "free",
    title: "recalc_days",
    days_after: days,
    remaining_days: remaining,
  };
}

/** Gigabyte packages instead of a term: the remaining days turn into traffic. */
const PACKAGES = {
  tariff_key: "packages",
  title: "Пакеты",
  description: "Трафик без срока",
  billing_model: "traffic",
  traffic_limit_strategy: "NO_RESET",
  effective_hwid_device_limit: 3,
  premium_enabled: false,
  traffic_packages: [50, 200, 500],
  actions: [
    {
      mode: "convert_days_to_gb",
      kind: "free",
      title: "convert_days_to_gb",
      converted_gb: 40,
      remaining_days: SAMPLE_DAYS_LEFT,
    },
    payment("buy_package", 250, { traffic_gb: 50 }),
    payment("buy_package", 700, { traffic_gb: 200 }),
    payment("buy_package", 1500, { traffic_gb: 500 }),
  ],
};

const UNLIMITED = {
  ...PERIOD,
  tariff_key: "unlimited",
  title: "Безлимитный семейный",
  description: "",
  monthly_gb: 0,
  effective_hwid_device_limit: 0,
  premium_enabled: true,
  premium_unlimited: true,
  premium_title: "LTE",
  actions: [recalc(SAMPLE_DAYS_LEFT), payment("paid_diff", 12990.5)],
};

export const CHECKOUT_SCREEN_CASES: Record<string, () => void> = {
  /** Every kind of target: a price with kopecks, no limits at all, gigabyte packages. */
  "change-kinds": () =>
    changeOptions((_options, targets) => ({ targets: [...targets, UNLIMITED, PACKAGES] })),
  /** One tariff to change to. */
  "change-one": () => changeOptions((_options, targets) => ({ targets: targets.slice(0, 1) })),
  /** From gigabyte packages to a term: four periods, each with its own price. */
  "change-periods": () =>
    changeOptions((_options, targets) => ({
      current: { ...PACKAGES, actions: undefined },
      targets: targets.slice(0, 1).map((target) => ({
        ...target,
        actions: [
          [30, "1 месяц", 380],
          [90, "3 месяца", 1090],
          [180, "6 месяцев", 1990],
          [365, "1 год", 3590],
        ].map(([days, title, price]) =>
          payment("buy_period", Number(price), { duration_days: days, title })
        ),
      })),
    })),
  /** The difference costs Telegram Stars too. */
  "change-stars": () =>
    changeOptions((_options, targets) => ({
      targets: targets.map((target) => ({
        ...target,
        actions: (target.actions as Payload[]).map((action) =>
          action.kind === "payment" ? { ...action, stars_price: 71 } : action
        ),
      })),
    })),
  /** As much premium traffic as plain, on both sides: equal words on one card. */
  "same-limits": () =>
    changeOptions((options, targets) => {
      const premium = { premium_enabled: true, premium_title: "LTE" };
      return {
        current: { ...(options.current as Payload), ...premium, premium_monthly_gb: 150 },
        targets: targets.map((target, index) => ({
          ...target,
          ...premium,
          ...(index
            ? { premium_monthly_gb: 10 }
            : { monthly_gb: 0, premium_unlimited: true, premium_monthly_gb: null }),
        })),
      };
    }),
  /** A catalog with copies: a tariff, a way to change to it, a sum, two packages under one id. */
  twins: () => {
    changeOptions((_options, targets) => ({
      targets: [...targets, targets[0]].map((target) => ({
        ...target,
        actions: [
          ...((target?.actions as Payload[]) || []),
          ...((target?.actions as Payload[]) || []).slice(0, 1),
        ],
      })),
    }));
    const options = (DEV_MOCK.data.device_topup_options || {}) as Payload;
    DEV_MOCK.data.device_topup_options = {
      ...options,
      plans: ((options.plans as Payload[]) || []).map((plan) => ({ ...plan, id: "devices" })),
    };
    currentDemoBalance().topup_presets = [300, 300, 500];
  },
  /** The same payment method twice. */
  "twin-methods": () => {
    const [first, ...rest] = DEV_MOCK.data.payment_methods;
    DEV_MOCK.data.payment_methods = [first, ...rest, { ...first }];
  },
  /** Nothing to change to. */
  "no-targets": () => changeOptions(() => ({ targets: [] })),
  /** The first traffic package costs only Stars. */
  "stars-package": () => {
    const options = (DEV_MOCK.data.topup_options || {}) as Payload;
    DEV_MOCK.data.topup_options = {
      ...options,
      plans: ((options.plans as Payload[]) || []).map((plan, index) =>
        index
          ? plan
          : { ...plan, price: 0, stars_price: 99, available_payment_method_ids: ["stars"] }
      ),
    };
  },
  /** Three devices in the tariff, the way most customers come for more. */
  "three-devices": () => {
    const options = (DEV_MOCK.data.device_topup_options || {}) as Payload;
    DEV_MOCK.data.device_topup_options = {
      ...options,
      current_limit: 3,
      plans: ((options.plans as Payload[]) || []).map((plan) => ({
        ...plan,
        valid_until_text: `${sampleEndText()} 12:00`,
      })),
    };
  },
  /** The server cannot tell how many devices the subscription has. */
  "unknown-devices": () => {
    const options = (DEV_MOCK.data.device_topup_options || {}) as Payload;
    DEV_MOCK.data.device_topup_options = { ...options, current_limit: null };
  },
};
