import { DEMO_DATASET } from "../demoDataset.js";
import { sampleSubscriptionFields } from "../../checkout/sampleSubscription";
import { withDemoAvatar } from "../demoAvatars.js";
import { readStoredDemoLanguage } from "../demoMockRuntime.js";
import { currentDemoBalance } from "../mockApi/balance.js";
import { checkoutAddons, DEMO_AUTO_RENEW_SUBSCRIPTION, DEV_MOCK } from "./devMock";
import { demoCheckoutMethods, demoCheckoutPlans } from "./checkoutDemo";
import { INSTALL_GUIDES_CONFIG } from "./installGuidesConfig";
import type { PreviewThemesCatalog } from "./types";
import { applyPaymentProvidersDemo } from "./paymentProviders";
import { applyCheckoutTariffsDemo } from "./checkoutLayoutDemo.js";
import { applyTariffLimitsDemo } from "./tariffLimits.js";
import { applyThemeScreensDemo, withDemoActivity } from "./themeScreensDemo";
import { INACTIVE_SUBSCRIPTION_FIELDS } from "../previewCustomer";

// The generated dataset is treated as a loose record: scenario code probes
// optional fields that older snapshots may not carry.
type DemoDatasetShape = Record<string, unknown> & {
  config?: Record<string, unknown>;
  adminPayments?: Record<string, unknown>[];
  currentUser?: Record<string, unknown> | null;
  currentSubscription?: Record<string, unknown> | null;
  devices?: Record<string, unknown>;
  plans?: Record<string, unknown>[];
  paymentMethods?: Record<string, unknown>[];
  referral?: Record<string, unknown>;
  webappSettings?: Record<string, unknown>;
  tariff_change_options?: Record<string, unknown>;
  topup_options?: Record<string, unknown>;
  device_topup_options?: Record<string, unknown>;
};

const DATASET = DEMO_DATASET as unknown as DemoDatasetShape;
const USER_BALANCE_PREVIEW_AMOUNT_MINOR = 128_450;

function setUserBalanceScenario(enabled: boolean): void {
  const balance = DEV_MOCK.data.balance;
  currentDemoBalance().enabled = enabled;
  const currencyScale = Number(balance.currency_scale || 2);
  const amountMinor = enabled ? USER_BALANCE_PREVIEW_AMOUNT_MINOR : 0;
  const amount = (amountMinor / 10 ** currencyScale).toFixed(currencyScale);

  Object.assign(balance, { enabled, amount_minor: amountMinor, amount });

  const sources = Array.isArray(balance.sources) ? balance.sources : [];
  const userSource = sources.find(
    (item) =>
      typeof item === "object" && item !== null && (item as Record<string, unknown>).id === "user"
  ) as Record<string, unknown> | undefined;
  if (userSource)
    Object.assign(userSource, { amount_minor: amountMinor, amount, recurring_available: enabled });
}

function applyPaymentPurchasesScenario(): void {
  const payments = DATASET.adminPayments;
  if (!payments?.length) return;
  const examples: Record<string, unknown>[] = [
    {
      amount: 1590,
      status: "succeeded",
      description: "Standard · 3 months",
      subscription_duration_months: 3,
      sale_mode: "subscription@standard",
      traffic_regular_gb: null,
      traffic_premium_gb: null,
      purchased_gb: null,
      purchased_hwid_devices: 2,
      purchases: [
        { kind: "traffic", amount: 150, unit: "gb", scope: "regular", mode: "limit" },
        { kind: "traffic", amount: 50, unit: "gb", scope: "premium", mode: "limit" },
        { kind: "hwid_devices", amount: 2, unit: "device", scope: null, mode: "limit" },
      ],
    },
    {
      amount: 480,
      status: "succeeded",
      description: "Standard · 1 month",
      subscription_duration_months: 1,
      sale_mode: "subscription@standard",
      traffic_regular_gb: null,
      traffic_premium_gb: null,
      purchased_gb: null,
      purchased_hwid_devices: 1,
      purchases: [{ kind: "hwid_devices", amount: 1, unit: "device", scope: null, mode: "limit" }],
    },
    {
      amount: 290,
      status: "succeeded",
      description: "",
      subscription_duration_months: null,
      sale_mode: "topup@standard",
      traffic_regular_gb: 50,
      traffic_premium_gb: null,
      purchased_gb: 50,
      purchased_hwid_devices: null,
      purchases: [{ kind: "traffic", amount: 50, unit: "gb", scope: "regular", mode: "topup" }],
    },
    {
      amount: 390,
      status: "succeeded",
      description: "",
      subscription_duration_months: null,
      sale_mode: "premium_topup@standard",
      traffic_regular_gb: null,
      traffic_premium_gb: 25,
      purchased_gb: 25,
      purchased_hwid_devices: null,
      purchases: [{ kind: "traffic", amount: 25, unit: "gb", scope: "premium", mode: "topup" }],
    },
  ];
  DATASET.adminPayments = payments.map((payment, index) =>
    examples[index] ? { ...payment, ...examples[index] } : payment
  );
}

/** The demo's devices with their activity (`themeScreensDemo.ts`). */
function demoDevices(devices: Record<string, unknown> | undefined) {
  const list = Array.isArray(devices?.devices)
    ? (devices.devices as Record<string, unknown>[])
    : [];
  return { ...devices, devices: withDemoActivity(list) };
}

export function applyDemoDataset(): void {
  const storedLanguage = readStoredDemoLanguage();
  const demoUser = withDemoAvatar(
    {
      ...(DATASET.currentUser || {}),
      id: (DATASET.currentUser?.id ?? DATASET.currentUser?.user_id) as number | string | null,
      language_code: storedLanguage || DATASET.currentUser?.language_code || "ru",
      telegram_notifications_status:
        DATASET.currentUser?.telegram_notifications_status || "enabled",
      telegram_notifications_enabled: DATASET.currentUser?.telegram_notifications_enabled ?? true,
      telegram_notifications_need_prompt:
        DATASET.currentUser?.telegram_notifications_need_prompt ?? false,
      telegram_notifications_start_link:
        DATASET.currentUser?.telegram_notifications_start_link ||
        "https://t.me/preview_bot?start=notifications",
    },
    160
  );

  Object.assign(DEV_MOCK.config, DATASET.config || {});
  DEV_MOCK.config.language = String(demoUser?.language_code || "ru");
  Object.assign(DEV_MOCK.data, {
    user: demoUser,
    // The demo tariff sells traffic at any time, so its offers can be tried without
    // using up the limit first.
    subscription: {
      ...(DATASET.currentSubscription || DEV_MOCK.data.subscription),
      topup_always_available: true,
    },
    devices: demoDevices(DATASET.devices || DEV_MOCK.data.devices),
    plans: DATASET.plans || DEV_MOCK.data.plans,
    payment_methods: DATASET.paymentMethods || DEV_MOCK.data.payment_methods,
    referral: {
      ...DEV_MOCK.data.referral,
      ...DATASET.referral,
      bonus_details: DEV_MOCK.data.referral.bonus_details,
    },
    tariff_change_options: DATASET.tariff_change_options || DEV_MOCK.data.tariff_change_options,
    topup_options: DATASET.topup_options || DEV_MOCK.data.topup_options,
    device_topup_options: DATASET.device_topup_options || DEV_MOCK.data.device_topup_options,
    settings: {
      ...DEV_MOCK.data.settings,
      ...(DATASET.webappSettings || {}),
    },
  });
  setUserBalanceScenario(false);
  DEV_MOCK.data.balance.recurring_enabled = true;
  currentDemoBalance().recurring_enabled = true;
}

function applyDemoTariffScenario(subscriptionPatch: Record<string, unknown> = {}): void {
  DEV_MOCK.data.subscription = {
    ...DEV_MOCK.data.subscription,
    ...(DATASET.currentSubscription || {}),
    ...subscriptionPatch,
    traffic_limit_strategy:
      subscriptionPatch.traffic_limit_strategy ||
      DATASET.currentSubscription?.traffic_limit_strategy ||
      DEV_MOCK.data.subscription.traffic_limit_strategy ||
      "MONTH",
  };
  DEV_MOCK.data.plans = DATASET.plans || [];
  DEV_MOCK.data.tariff_change_options =
    DATASET.tariff_change_options || DEV_MOCK.data.tariff_change_options;
  DEV_MOCK.data.topup_options = DATASET.topup_options || DEV_MOCK.data.topup_options;
  DEV_MOCK.data.device_topup_options =
    DATASET.device_topup_options || DEV_MOCK.data.device_topup_options;
}

function applyInactiveSubscriptionScenario({ trialAvailable = false } = {}): void {
  DEV_MOCK.data.settings.traffic_mode = false;
  DEV_MOCK.data.settings.trial_enabled = true;
  DEV_MOCK.data.settings.trial_available = Boolean(trialAvailable);
  DEV_MOCK.data.settings.trial_requires_oauth = false;
  DEV_MOCK.data.settings.trial_requires_telegram = false;
  DEV_MOCK.data.settings.trial_block_reason = "";
  DEV_MOCK.data.settings.trial_duration_days = 5;
  DEV_MOCK.data.settings.trial_traffic_limit_gb = 10;
  // The same fields the theme editor's preview gives a customer whose subscription ended.
  DEV_MOCK.data.subscription = {
    ...DEV_MOCK.data.subscription,
    ...INACTIVE_SUBSCRIPTION_FIELDS,
    remaining_text: "Подписка не активна",
  };
  DEV_MOCK.data.settings.my_devices_enabled = true;
  DEV_MOCK.data.devices = {
    ok: true,
    enabled: true,
    current_devices: 0,
    max_devices: 0,
    max_devices_label: "∞",
    devices: [],
  };
  DEV_MOCK.data.plans = DATASET.plans || DEV_MOCK.data.plans;
  DEV_MOCK.data.tariff_change_options =
    DATASET.tariff_change_options || DEV_MOCK.data.tariff_change_options;
}

type EmailOnlyAccountPatch = {
  email?: string;
  referredById?: number | null;
};

function applyEmailOnlyAccountPatch({
  email = "preview-user@mailinator.com",
  referredById = null,
}: EmailOnlyAccountPatch = {}): void {
  DEV_MOCK.data.user = {
    ...(DEV_MOCK.data.user || {}),
    telegram_id: null,
    telegram_linked: false,
    email,
    email_verified: true,
    referred_by_id: referredById,
  };
}

function applyPreviewThemeToCatalog(
  catalog: PreviewThemesCatalog | null | undefined,
  themeKey: string,
  variant: string | null
): void {
  if (!catalog) return;
  catalog.default_theme = themeKey;
  for (const theme of catalog.themes || []) {
    const isDefaultTheme = theme.key === themeKey;
    theme.default = isDefaultTheme;
    if (isDefaultTheme && variant && theme.variants?.[variant]) {
      theme.active_variant = variant;
      theme.tokens = {
        ...(theme.tokens || {}),
        ...(theme.variants[variant] || {}),
      };
    }
  }
}

export function applyPreviewMock(kind: unknown): void {
  const mode = String(kind || "")
    .trim()
    .toLowerCase();

  if (applyThemeScreensDemo(mode)) return;
  if (mode === "tariff-limits" || mode === "tariff-limits-purchase") {
    applyTariffLimitsDemo();
    if (mode === "tariff-limits-purchase") {
      DEV_MOCK.data.subscription.active = false;
      DEV_MOCK.data.subscription.status = "INACTIVE";
    }
    return;
  }

  if (mode === "payment-providers") {
    applyPreviewMock("checkout-addons");
    applyPaymentProvidersDemo();
    return;
  }

  if (mode === "future-providers") {
    applyPreviewMock("auth");
    return;
  }

  if (mode === "legacy-themes") {
    for (const catalog of [DEV_MOCK.config.themesCatalog, DEV_MOCK.data.themes_catalog]) {
      if (!catalog.themes.some((theme) => theme.key === "CustomTheme"))
        catalog.themes.push({
          key: "CustomTheme",
          names: { en: "CustomTheme", ru: "CustomTheme" },
          enabled: true,
          tokens: { bg: "#123456", accent: "#abcdef" },
          variants: { light: { bg: "#f1f5f9" } },
        });
      applyPreviewThemeToCatalog(catalog, "CustomTheme", null);
    }
    return;
  }

  const previewTheme = (DEV_MOCK.config.themesCatalog.themes || []).find(
    (theme) => theme.key === mode
  );
  if (previewTheme) {
    const themeKey = previewTheme.variant_alias_for || previewTheme.key;
    const variant = previewTheme.variant_alias_for
      ? previewTheme.active_variant || String(previewTheme.tokens?.color_scheme || "") || mode
      : previewTheme.active_variant || String(previewTheme.tokens?.color_scheme || "") || null;
    applyPreviewThemeToCatalog(DEV_MOCK.config.themesCatalog, themeKey, variant);
    applyPreviewThemeToCatalog(DEV_MOCK.data.themes_catalog, themeKey, variant);
    return;
  }

  if (mode === "payments-addons" || mode === "payments_addons" || mode === "payment-purchases") {
    applyPaymentPurchasesScenario();
    return;
  }

  if (mode === "guides" || mode === "install") {
    DEV_MOCK.data.settings.subscription_guides_enabled = true;
    DEV_MOCK.data.subscription_guides = {
      ...DEV_MOCK.data.subscription_guides,
      enabled: true,
      config: INSTALL_GUIDES_CONFIG,
    };
    return;
  }

  // Auto renewal on the compact home: the compact view is the active theme's.
  if (mode === "auto-renew-compact") {
    applyPreviewMock("auto-renew");
    applyPreviewMock("compact");
    return;
  }

  // Every part of the home subscription at once, for the check of theme settings
  // (e2e/theme-visible-effects.spec.ts): a tariff with auto renewal, and the balance.
  if (mode === "theme-home") {
    applyPreviewMock("auto-renew");
    DEV_MOCK.data.settings.user_balance_enabled = true;
    setUserBalanceScenario(true);
    // The last paid period, for the bar of the term.
    DEV_MOCK.data.subscription.last_paid_duration_days = 30;
    return;
  }

  // The states of the customer a theme's hero has a picture for (visibleEffects.json).
  if (["theme-ended", "theme-expiring", "theme-trial", "theme-low"].includes(mode)) {
    applyPreviewMock("theme-home");
    const sub = DEV_MOCK.data.subscription;
    if (mode === "theme-low") {
      sub.traffic_used_bytes = Math.round(Number(sub.traffic_limit_bytes) * 0.85);
      return;
    }
    if (mode === "theme-ended") Object.assign(sub, { active: false, status: "EXPIRED" });
    else if (mode === "theme-trial") sub.is_trial = true;
    else sub.end_date = new Date(Date.now() + 10 * 3_600_000).toISOString();
    return;
  }

  // The subscriptions the views of the home screen are hardest for: a name of long words, one
  // without an end or a limit, and a customer who never had one.
  if (["theme-long", "theme-endless", "theme-none"].includes(mode)) {
    applyPreviewMock(mode === "theme-none" ? "inactive" : "theme-home");
    const sub = DEV_MOCK.data.subscription;
    if (mode === "theme-long") sub.tariff_name = "Семейный безлимитный для всей семьи";
    else if (mode === "theme-endless")
      Object.assign(sub, {
        end_date: "2099-12-31T00:00:00Z",
        end_date_text: "31.12.2099",
        traffic_limit_bytes: 0,
        last_paid_duration_days: 0,
      });
    else Object.assign(sub, { status: "", end_date: "", tariff_name: "", tariff_key: "" });
    return;
  }

  if (mode === "user-balance" || mode === "user_balance" || mode === "balance") {
    DEV_MOCK.data.settings.user_balance_enabled = true;
    setUserBalanceScenario(true);
    return;
  }

  if (
    mode === "balance-recurring" ||
    mode === "balance-recurring-trial" ||
    mode === "balance-recurring-admin" ||
    mode === "balance-recurring-partial" ||
    mode === "balance-recurring-methods" ||
    mode === "balance-recurring-methods-partial"
  ) {
    applyPreviewMock(
      mode.endsWith("-partial") ? "checkout-balance-partial" : "checkout-balance-full"
    );
    const snapshot = currentDemoBalance();
    snapshot.recurring_enabled = true;
    DEV_MOCK.data.balance.recurring_enabled = true;
    DEV_MOCK.data.plans = DEV_MOCK.data.plans.map((plan) => ({
      ...plan,
      checkout_addons: checkoutAddons(Number(plan.months || 1)),
    }));
    if (mode === "balance-recurring-trial" || mode === "balance-recurring-admin") {
      const provider = mode.endsWith("trial") ? "trial" : "admin";
      const defaultTariffKey = DEV_MOCK.data.plans.find(
        (plan) => plan.is_default_tariff
      )?.tariff_key;
      Object.assign(DEV_MOCK.data.subscription, {
        active: true,
        provider,
        balance_renewal_eligible_tariff_key:
          (provider === "admin" ? DEV_MOCK.data.subscription.tariff_key : null) || defaultTariffKey,
        auto_renew_enabled: false,
        auto_renew_available: false,
        auto_renew_can_enable: false,
      });
      DEV_MOCK.data.plans = DEV_MOCK.data.plans.map((plan) => ({
        ...plan,
        duration_days: plan.duration_days || Number(plan.months || 1) * 30,
      }));
    }
    if (mode.startsWith("balance-recurring-methods")) {
      DEV_MOCK.data.payment_methods.push(
        { id: "stars", name: "Telegram Stars", icon: "Star", balance_supported: false },
        { id: "wata_subscription", name: "WATA", icon: "CreditCard", balance_supported: true },
        { id: "oxapay", name: "OxaPay", icon: "Bitcoin", balance_supported: true }
      );
      DEV_MOCK.data.subscription.active = true;
      DEV_MOCK.data.subscription.extra_hwid_devices = 1;
      DEV_MOCK.data.plans = DEV_MOCK.data.plans.map((plan) => {
        const addons = checkoutAddons(Number(plan.months || 1));
        addons.devices.options.at(-1)!.stars_price = 0;
        addons.traffic.options.at(-1)!.stars_price = 0;
        return {
          ...plan,
          checkout_addons: addons,
          checkout_addons_unavailable_payment_method_ids: ["tribute", "wata_subscription"],
          available_payment_method_ids: [
            "tribute",
            "stars",
            "wata_subscription",
            "oxapay",
            "platega_sbp",
          ],
          externally_managed_price_method_ids: ["oxapay"],
          hwid_renewal: {
            available: true,
            device_count: 1,
            price: 40 * Number(plan.months || 1),
            stars_price: 0,
            currency: "RUB",
          },
        };
      });
    }
    if (mode === "balance-recurring-partial") {
      snapshot.sources.forEach((source) => {
        source.amount_minor = 10_000;
        source.amount = "100.00";
      });
      snapshot.amount_minor = 10_000;
      snapshot.amount = "100.00";
    }
    return;
  }

  if (mode === "compact" || mode === "compact-home" || mode === "compact_home") {
    // «Compact home» is the view of the active theme.
    for (const catalog of [DEV_MOCK.config.themesCatalog, DEV_MOCK.data.themes_catalog]) {
      catalog.themes = catalog.themes.map((theme) =>
        theme.key === catalog.default_theme
          ? { ...theme, looks: { ...theme.looks, home_view: "compact" } }
          : theme
      );
    }
    DEV_MOCK.data.subscription = {
      ...DEV_MOCK.data.subscription,
      traffic_limit_strategy: "MONTH",
      traffic_next_reset_text: "13.10.2026",
    };
    return;
  }

  if (mode === "server-status" || mode === "server_status" || mode === "status") {
    DEV_MOCK.config.serverStatusInternal = true;
    DEV_MOCK.config.serverStatusShowOnHome = true;
    return;
  }

  if (mode === "auth" || mode === "login" || mode === "register") {
    DEV_MOCK.data.auth_demo = {
      ...(DEV_MOCK.data.auth_demo || {}),
      enabled: true,
      email: "3252a8@proton.me",
      code: "123456",
      password: "demo-password",
      telegram_id: 7410865527,
      telegram_username: "u3252a8",
      telegram_first_name: "3252a8",
      telegram_last_name: "",
    };
    DEV_MOCK.config.authProviders = ["telegram", "email", "google"];
    DEV_MOCK.data.settings.email_auth_enabled = true;
    DEV_MOCK.data.settings.auth_providers = ["telegram", "email", "google"];
    DEV_MOCK.data.settings.trial_enabled = true;
    DEV_MOCK.data.settings.trial_available = true;
    const previewSearch = new URLSearchParams(
      typeof window === "undefined" ? "" : window.location.search
    );
    if (previewSearch.get("provider_demo") === "future") {
      const providers = ["telegram", "email", "google", "yandex", "discord", "future-provider"];
      DEV_MOCK.config.authProviders = providers;
      DEV_MOCK.data.settings.auth_providers = providers;
      DEV_MOCK.data.user.external_identities = [
        { provider: "discord", display_name: "Discord user", can_unlink: true },
        ...(previewSearch.get("future_linked") === "1"
          ? [{ provider: "future-provider", display_name: "Future user", can_unlink: true }]
          : []),
      ];
    }
    return;
  }

  if (mode === "partner-referral-disabled" || mode === "partner_referral_disabled") {
    DEV_MOCK.data.settings.partner_program_enabled = true;
    DEV_MOCK.data.settings.referral_program_enabled = false;
    DEV_MOCK.config.referralProgramEnabled = false;
    return;
  }

  if (mode === "partner-referral-enabled" || mode === "partner_referral_enabled") {
    DEV_MOCK.data.settings.partner_program_enabled = true;
    DEV_MOCK.data.settings.referral_program_enabled = true;
    DEV_MOCK.config.referralProgramEnabled = true;
    return;
  }

  if (
    mode === "trial-oauth" ||
    mode === "trial_requires_oauth" ||
    mode === "trial-telegram" ||
    mode === "trial_requires_telegram"
  ) {
    applyInactiveSubscriptionScenario();
    applyEmailOnlyAccountPatch({ email: "trial-user@mailinator.com" });
    DEV_MOCK.data.settings.trial_enabled = true;
    DEV_MOCK.data.settings.trial_available = false;
    DEV_MOCK.data.settings.trial_requires_oauth = true;
    DEV_MOCK.data.settings.trial_requires_telegram = true;
    DEV_MOCK.data.settings.trial_block_reason = "oauth_required";
    DEV_MOCK.data.referral = {
      ...(DEV_MOCK.data.referral || {}),
      welcome_bonus_days: 3,
      welcome_bonus_requires_telegram: false,
      welcome_bonus_block_reason: "",
    };
    return;
  }

  if (
    mode === "referral-telegram" ||
    mode === "referral_welcome_telegram" ||
    mode === "referral-welcome-telegram"
  ) {
    applyInactiveSubscriptionScenario();
    applyEmailOnlyAccountPatch({
      email: "referral-user@mailinator.com",
      referredById: 910001,
    });
    DEV_MOCK.data.settings.trial_enabled = true;
    DEV_MOCK.data.settings.trial_available = false;
    DEV_MOCK.data.settings.trial_requires_oauth = false;
    DEV_MOCK.data.settings.trial_requires_telegram = false;
    DEV_MOCK.data.settings.trial_block_reason = "";
    DEV_MOCK.data.referral = {
      ...(DEV_MOCK.data.referral || {}),
      welcome_bonus_days: 3,
      welcome_bonus_without_telegram_enabled: false,
      welcome_bonus_requires_telegram: true,
      welcome_bonus_block_reason: "telegram_required",
    };
    return;
  }

  if (mode === "notifications" || mode === "telegram-notifications" || mode === "needs-bot") {
    DEV_MOCK.data.user = {
      ...(DEV_MOCK.data.user || {}),
      telegram_linked: true,
      telegram_notifications_status: "needs_start",
      telegram_notifications_enabled: false,
      telegram_notifications_need_prompt: true,
      telegram_notifications_start_link: "https://t.me/preview_bot?start=notifications",
    };
    return;
  }

  if (mode === "notifications-blocked") {
    DEV_MOCK.data.user = {
      ...(DEV_MOCK.data.user || {}),
      telegram_linked: true,
      telegram_notifications_status: "blocked",
      telegram_notifications_enabled: false,
      telegram_notifications_need_prompt: true,
      telegram_notifications_start_link: "https://t.me/preview_bot?start=notifications",
    };
    return;
  }

  if (
    mode === "checkout-addons" ||
    mode === "checkout_addons" ||
    mode === "subscription-extras" ||
    mode === "checkout-no-addons"
  ) {
    DEV_MOCK.data.settings = {
      ...DEV_MOCK.data.settings,
      traffic_mode: false,
      my_devices_enabled: true,
      payment_methods_display_mode: "dropdown",
    };
    DEV_MOCK.data.subscription = {
      ...DEV_MOCK.data.subscription,
      tariff_key: "pro",
      tariff_name: "PRO",
      tariff_description: "100 GB, premium-серверы и 5 устройств",
      billing_model: "period",
      traffic_limit: "100 GB",
      traffic_limit_bytes: 107374182400,
      premium_limit: "50 GB",
      premium_limit_bytes: 53687091200,
      premium_baseline_bytes: 53687091200,
      max_devices: 5,
    };
    const plans = demoCheckoutPlans();
    DEV_MOCK.data.plans =
      mode === "checkout-no-addons"
        ? plans.map(({ checkout_addons: _checkoutAddons, ...plan }) => plan)
        : plans;
    DEV_MOCK.data.payment_methods = demoCheckoutMethods();
    return;
  }

  if (mode === "checkout-balance-partial" || mode === "checkout-balance-full") {
    applyPreviewMock("checkout-no-addons");
    const full = mode === "checkout-balance-full";
    DEV_MOCK.data.settings.user_balance_enabled = true;
    DEV_MOCK.data.balance = {
      ...DEV_MOCK.data.balance,
      enabled: true,
      currency: "RUB",
      currency_scale: 2,
      sources: ["user", "partner"].map((id) => ({
        id,
        available: true,
        recurring_available: true,
        amount_minor: full ? 1_000_000 : 10_000,
      })),
    };
    DEV_MOCK.data.payment_methods = [
      { id: "tribute", name: "Tribute", icon: "CreditCard", balance_supported: false },
      ...(!full
        ? [{ id: "platega_sbp", name: "СБП", icon: "Smartphone", balance_supported: true }]
        : []),
    ];
    DEV_MOCK.data.plans = DEV_MOCK.data.plans.map((plan) => ({
      ...plan,
      available_payment_method_ids: ["tribute", "platega_sbp"],
    }));
    Object.assign(currentDemoBalance(), DEV_MOCK.data.balance);
    return;
  }

  if (mode.startsWith("checkout-tariffs")) {
    if (mode !== "checkout-tariffs-renewal") applyInactiveSubscriptionScenario();
    applyCheckoutTariffsDemo(mode);
    return;
  }

  if (mode === "tariffs") {
    DEV_MOCK.data.settings.traffic_mode = false;
    if (DATASET.plans?.length) {
      applyDemoTariffScenario();
      return;
    }
    const period = sampleSubscriptionFields(28, new Date(), DEV_MOCK.config.language);
    DEV_MOCK.data.subscription = {
      ...DEV_MOCK.data.subscription,
      ...period,
      tariff_key: "standard",
      tariff_name: "Стандарт",
      tariff_description: "100 GB каждый месяц",
      billing_model: "period",
      traffic_limit_strategy: "MONTH",
    };
    DEV_MOCK.data.plans = [
      {
        id: "standard:period:1",
        tariff_key: "standard",
        tariff_name: "Стандарт",
        tariff_description: "100 GB каждый месяц",
        billing_model: "period",
        months: 1,
        price: 150,
        currency: "RUB",
        title: "Стандарт",
        subtitle: "1 месяц",
        sale_mode: "subscription",
      },
      {
        id: "standard:period:3",
        tariff_key: "standard",
        tariff_name: "Стандарт",
        tariff_description: "100 GB каждый месяц",
        billing_model: "period",
        months: 3,
        price: 400,
        currency: "RUB",
        title: "Стандарт",
        subtitle: "3 месяца",
        sale_mode: "subscription",
      },
      {
        id: "business:period:1",
        tariff_key: "business",
        tariff_name: "Business",
        tariff_description: "500 GB и premium-серверы",
        billing_model: "period",
        months: 1,
        price: 690,
        currency: "RUB",
        title: "Business",
        subtitle: "1 месяц",
        sale_mode: "subscription",
      },
    ];
    DEV_MOCK.data.tariff_change_options = {
      ok: true,
      current: {
        tariff_key: "standard",
        title: "Стандарт",
        description: "100 GB каждый месяц",
        billing_model: "period",
        monthly_gb: 100,
        expires_at: period.end_date_text,
      },
      targets: [
        {
          tariff_key: "business",
          title: "Business",
          description: "500 GB и premium-серверы",
          billing_model: "period",
          monthly_gb: 500,
          price: 690,
          currency: "RUB",
          actions: [
            {
              mode: "recalc_days",
              kind: "free",
              title: "Пересчитать дни",
              days_after: 12,
              remaining_days: period.days_left,
            },
            {
              mode: "paid_diff",
              kind: "payment",
              title: "Доплатить разницу",
              price: 240,
              currency: "RUB",
            },
          ],
        },
      ],
    };
    DEV_MOCK.data.topup_options = {
      ok: true,
      topup_kind: "regular",
      traffic_mode: false,
      tariff_key: "standard",
      regular: {
        can_topup: true,
        monthly_limit_gb: 100,
        used_gb: 86,
        available_gb: 14,
        packages: [
          { gb: 10, price: 99, currency: "RUB" },
          { gb: 50, price: 399, currency: "RUB" },
        ],
      },
      premium: {
        can_topup: true,
        monthly_limit_gb: 25,
        used_gb: 24,
        available_gb: 1,
        packages: [
          { gb: 10, price: 190, currency: "RUB" },
          { gb: 25, price: 390, currency: "RUB" },
        ],
      },
      plans: [
        {
          id: "standard:topup:10",
          tariff_key: "standard",
          tariff_name: "Стандарт",
          sale_mode: "topup",
          traffic_gb: 10,
          months: 10,
          price: 99,
          currency: "RUB",
          title: "10 GB",
          subtitle: "Стандарт",
        },
        {
          id: "standard:premium_topup:10",
          tariff_key: "standard",
          tariff_name: "Стандарт",
          sale_mode: "premium_topup",
          traffic_gb: 10,
          months: 10,
          price: 190,
          currency: "RUB",
          title: "Premium 10 GB",
          subtitle: "Стандарт",
        },
      ],
    };
    DEV_MOCK.data.device_topup_options = {
      ok: true,
      current_devices: 1,
      max_devices: 2,
      available_extra_devices: 3,
      packages: [
        { count: 1, price: 120, currency: "RUB" },
        { count: 3, price: 290, currency: "RUB" },
      ],
      plans: [
        {
          id: "standard:hwid:1",
          tariff_key: "standard",
          tariff_name: "Стандарт",
          sale_mode: "hwid_device",
          purchased_hwid_devices: 1,
          price: 120,
          currency: "RUB",
          title: "+1 устройство",
        },
      ],
    };
  } else if (
    mode === "auto-renew" ||
    mode === "autorenew" ||
    mode === "recurring" ||
    mode === "subscription-auto-renew"
  ) {
    DEV_MOCK.data.settings.traffic_mode = false;
    applyDemoTariffScenario(DEMO_AUTO_RENEW_SUBSCRIPTION);
  } else if (mode === "depleted") {
    DEV_MOCK.data.settings.traffic_mode = false;
    DEV_MOCK.data.settings.trial_available = false;
    if (DATASET.plans?.length) {
      const limitBytes = Number(DATASET.currentSubscription?.traffic_limit_bytes || 0);
      applyDemoTariffScenario({
        traffic_used: DATASET.currentSubscription?.traffic_limit || "150 GB",
        traffic_used_bytes: limitBytes,
      });
      return;
    }
    return;
  } else if (mode === "no-subscription" || mode === "inactive") {
    applyInactiveSubscriptionScenario();
  } else if (mode === "devices") {
    const baseDevices = DEV_MOCK.data.devices || {};
    const baseList = Array.isArray(baseDevices.devices) ? baseDevices.devices : [];
    const ownerHwids = [
      "D3MO15PR6DAC43C092BA7D168BA91F22",
      "D3MOMAC1-508D-4D14-801A-6B438E44AB22",
      "D3MOANDR205E8C93…4D2170D1BCDD10",
    ];
    const devices = [
      ...baseList.map((device, index) => ({
        ...device,
        hwid_short: ownerHwids[index] ?? device.hwid_short,
      })),
      {
        display_name: "iPad Pro",
        platform_label: "iPadOS 18.4",
        user_agent: "Streisand/1.6 CFNetwork",
        created_at_text: "18.05.2026 12:30",
        hwid_short: "D3MOIPAD6210C84E32C4BB7D027712AA",
        token: "demo-device-ipad",
        can_disconnect: true,
      },
      {
        display_name: "Windows Laptop",
        platform_label: "Windows 11",
        user_agent: "Hiddify/2.5.7",
        created_at_text: "21.05.2026 19:45",
        hwid_short: "D3MOWIN7A1467D0F0859C8543750CC91",
        token: "demo-device-windows",
        can_disconnect: true,
      },
      {
        display_name: "Ubuntu Desktop",
        platform_label: "Ubuntu 24.04",
        user_agent: "v2rayA/2.2.6",
        created_at_text: "24.05.2026 08:15",
        hwid_short: "D3MOLNXF879AB3C3…F7398B653F0BB4",
        token: "demo-device-linux",
        can_disconnect: true,
      },
    ]
      .slice(0, 6)
      .map((device, index) => ({ ...device, index: index + 1 }));
    DEV_MOCK.data.settings.my_devices_enabled = true;
    DEV_MOCK.data.devices = {
      ...baseDevices,
      ok: true,
      enabled: true,
      current_devices: 6,
      max_devices: 6,
      max_devices_label: "6",
      devices,
    };
    DEV_MOCK.data.subscription = {
      ...DEV_MOCK.data.subscription,
      active: true,
      max_devices: 6,
      can_topup_devices: true,
      extra_hwid_devices: 0,
      extra_hwid_devices_valid_until_text: "",
    };
    DEV_MOCK.data.device_topup_options = {
      ok: true,
      enabled: true,
      tariff_key: "standard",
      tariff_name: "Стандарт",
      current_limit: 6,
      current_devices: 6,
      max_devices: 6,
      available_extra_devices: 3,
      extra_hwid_devices: 0,
      extra_hwid_devices_valid_until_text: "",
      renewal_available: false,
      renewal_recommended_count: 0,
      plans: [
        {
          id: "standard:hwid:1",
          tariff_key: "standard",
          tariff_name: "Стандарт",
          sale_mode: "hwid_devices",
          purchased_hwid_devices: 1,
          price: 120,
          currency: "RUB",
          title: "+1 устройство",
          subtitle: "Стандарт",
          device_count: 1,
          traffic_bonus_gb: 15,
        },
        {
          id: "standard:hwid:3",
          tariff_key: "standard",
          tariff_name: "Стандарт",
          sale_mode: "hwid_devices",
          purchased_hwid_devices: 3,
          price: 290,
          currency: "RUB",
          title: "+3 устройства",
          subtitle: "Стандарт",
          device_count: 3,
          traffic_bonus_gb: 45,
        },
      ],
    };
  } else if (mode === "trial" || mode === "trial-captcha" || mode === "trial-captcha-paid") {
    applyInactiveSubscriptionScenario({ trialAvailable: true });
    DEV_MOCK.data.settings.trial_captcha_enabled = mode !== "trial";
    DEV_MOCK.data.settings.trial_payment_enabled = mode === "trial-captcha-paid";
    if (mode === "trial-captcha-paid") {
      DEV_MOCK.data.settings.trial_payment_plan = {
        id: "trial:activation",
        sale_mode: "trial",
        duration_days: 5,
        traffic_gb: 10,
        price: 10,
        stars_price: 5,
        currency: "RUB",
      };
    }
  }
}
