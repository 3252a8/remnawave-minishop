import { DATASET, defaultClone, type DemoRecord, type DemoTicket } from "./dataset";

let demoPromosState: DemoRecord[] | null = null;
let demoAdsState: DemoRecord[] | null = null;
let demoSupportTicketsState: DemoTicket[] | null = null;
let demoSupportMessagesState: Record<string, DemoRecord[]> | null = null;
let demoTariffsState: DemoRecord | null = null;
let demoBroadcastsState: DemoRecord[] | null = null;
let demoPaymentSequence = 20000;

export type DemoSettingsChange = { value?: unknown; deleted: boolean };

const DEMO_SETTINGS_STORAGE_KEY = "minishop-demo-settings-changes";
const DEMO_PERSISTED_SETTING_KEYS = new Set([
  "USER_BALANCE_ENABLED",
  "USER_BALANCE_RECURRING_ENABLED",
  "PARTNER_BALANCE_PAYMENT_ENABLED",
  "CHECKOUT_VERIFIED_EMAIL_REQUIRED",
  "PAYMENT_METHODS_DISPLAY_MODE",
  "SUBSCRIPTION_PURCHASE_DESCRIPTION_ENABLED",
  "SUBSCRIPTION_PURCHASE_DESCRIPTION_RU",
  "SUBSCRIPTION_PURCHASE_DESCRIPTION_EN",
  "WEBAPP_TITLE",
  "WEBAPP_ADMIN_ON_START",
  "WEBAPP_LOGO_URL",
  "WEBAPP_USER_THEME_MODE_ENABLED",
  "WEBAPP_ADMIN_THEME_EFFECTS_ENABLED",
  "WEBAPP_CHECKOUT_ADDON_VALUE_ANIMATION_ENABLED",
  "WEBAPP_CHECKOUT_ADDON_EDITOR_EXPANDED_BY_DEFAULT",
  "SERVER_STATUS_SHOW_ON_HOME",
  "SERVER_STATUS_PROVIDER",
  "SERVER_STATUS_KUMA_URL",
  "SERVER_STATUS_MAINTENANCE_APPEARANCE_JSON",
]);

function persistedKey(key: string) {
  return DEMO_PERSISTED_SETTING_KEYS.has(key) || /^PAYMENT_.+_WEBAPP_ICON$/.test(key);
}

function loadDemoSettingsChanges(): [string, DemoSettingsChange][] {
  try {
    if (typeof window === "undefined") return [];
    const raw = window.sessionStorage.getItem(DEMO_SETTINGS_STORAGE_KEY);
    const entries = raw ? JSON.parse(raw) : [];
    return Array.isArray(entries)
      ? entries.filter(
          (entry): entry is [string, DemoSettingsChange] =>
            Array.isArray(entry) && persistedKey(String(entry[0]))
        )
      : [];
  } catch (_error) {
    return [];
  }
}

export const demoSettingsChanges = new Map<string, DemoSettingsChange>(loadDemoSettingsChanges());

export function storeDemoSettingsChanges(): void {
  try {
    if (typeof window === "undefined") return;
    window.sessionStorage.setItem(
      DEMO_SETTINGS_STORAGE_KEY,
      JSON.stringify([...demoSettingsChanges.entries()].filter(([key]) => persistedKey(key)))
    );
  } catch (_error) {
    // The demo remains usable when storage is unavailable (for example, in a strict iframe).
  }
}

export type DemoPaymentStatus = {
  status: string;
  paid: boolean;
  sale_mode: string;
  device_count: number;
  applied: boolean;
};

export const demoPaymentStatuses = new Map<string, DemoPaymentStatus>();

const deviceTopupSaleModes = new Set(["hwid_device", "hwid_devices", "hwid_devices_renewal"]);

export function isDeviceTopupSaleMode(value: unknown): boolean {
  return deviceTopupSaleModes.has(String(value || "").toLowerCase());
}

export function nextDemoPaymentId(): number {
  return ++demoPaymentSequence;
}

export function demoPromos(): DemoRecord[] {
  if (!demoPromosState) {
    demoPromosState = defaultClone(DATASET.promos || []);
    demoPromosState.push({
      id: 3150,
      code: "PARTNER15",
      bonus_days: 0,
      discount_percent: 15,
      partner_id: 10001,
      partner_enabled: true,
      max_activations: 100,
      current_activations: 8,
      is_active: true,
      valid_until: null,
      created_at: "2026-02-09T12:00:00Z",
    });
    if (
      typeof window !== "undefined" &&
      new URLSearchParams(window.location.search).get("mock") === "promo-sources"
    ) {
      demoPromosState.push(
        ...[
          {
            code: "OFFER-17",
            origin: "crm_flow_17",
            issuance_source: { kind: "plugin", plugin: "crm", reason: "flow_17" },
          },
          { code: "BIRTHDAY-26", origin: "birthday-2026", issuance_source: { kind: "birthday" } },
          { code: "LOYALTY-7", origin: "admin", issuance_source: { kind: "manual" } },
          { code: "BIRTHDAY-25", origin: "birthday-2025", issuance_source: { kind: "birthday" } },
          {
            code: "OFFER-24",
            origin: "crm_flow_24",
            issuance_source: { kind: "plugin", plugin: "crm", reason: "flow_24" },
          },
        ].map((source, index) => ({
          ...source,
          id: 3151 + index,
          user_id: 9101,
          user_name: "Алекс Соколов",
          bonus_days: 7,
          applies_to: "subscription",
          max_activations: 1,
          current_activations: 0,
          is_active: true,
          valid_until: null,
          created_at: `2026-02-${15 - index}T12:00:00Z`,
        }))
      );
    }
  }
  return demoPromosState;
}

export function setDemoPromos(next: DemoRecord[]): void {
  demoPromosState = next;
}

export function demoAds(): DemoRecord[] {
  if (!demoAdsState) demoAdsState = defaultClone(DATASET.ads || []);
  return demoAdsState;
}

export function setDemoAds(next: DemoRecord[]): void {
  demoAdsState = next;
}

export function demoSupportTickets(): DemoTicket[] {
  if (!demoSupportTicketsState) {
    demoSupportTicketsState = defaultClone(DATASET.supportTickets || []);
    // A customer who waits for an answer has written something nobody opened yet.
    for (const ticket of demoSupportTicketsState) {
      if (ticket.status === "awaiting_admin") ticket.unread_admin_count ||= 1;
    }
  }
  return demoSupportTicketsState;
}

export function demoSupportMessages(): Record<string, DemoRecord[]> {
  if (!demoSupportMessagesState) {
    demoSupportMessagesState = defaultClone(DATASET.supportMessages || {});
    const message = demoSupportMessagesState["4101"]?.find((item) => item.author_role === "user");
    if (message && new URLSearchParams(window.location.search).get("mock") === "support-images") {
      message.image_ids = ["demo-ticket-mobile", "demo-ticket-desktop"];
    }
  }
  return demoSupportMessagesState;
}

export function demoTariffs(): DemoRecord {
  if (!demoTariffsState) {
    demoTariffsState = defaultClone(
      DATASET.tariffsCatalog || {
        default_tariff: "",
        topup_packages_default: { rub: [], stars: [] },
        tariffs: [],
      }
    );
    const tariffs = Array.isArray(demoTariffsState.tariffs)
      ? (demoTariffsState.tariffs as DemoRecord[])
      : [];
    // Keep the immutable dump-backed dataset untouched while presenting the
    // current checkout-device contract in the interactive demo.
    const checkoutDemoTariff = tariffs.find((tariff) => tariff.key === "standard");
    if (checkoutDemoTariff) {
      const firstMonth = checkoutDemoTariff.period_unit === "day" ? 30 : 1;
      checkoutDemoTariff.referral_referee_balance_minor = { [firstMonth]: 2500 };
      const checkoutAddons = (checkoutDemoTariff.checkout_addons || {}) as DemoRecord;
      checkoutDemoTariff.checkout_addons = {
        ...checkoutAddons,
        devices: {
          enabled: true,
          max_extra_devices: 5,
          price_per_device: 79,
          stars_price_per_device: 40,
        },
        traffic: { enabled: true },
        premium_traffic: { enabled: true },
      };
      // Model a previously sold period whose metadata must remain available
      // without returning it to the admin editor or storefront.
      checkoutDemoTariff.prices_rub = {
        ...((checkoutDemoTariff.prices_rub || {}) as DemoRecord),
        24: 11990,
      };
      checkoutDemoTariff.prices_stars = {
        ...((checkoutDemoTariff.prices_stars || {}) as DemoRecord),
        24: 6000,
      };
    }
  }
  return demoTariffsState;
}

export function setDemoTariffs(next: DemoRecord): void {
  demoTariffsState = next;
}

function initialDemoBroadcasts(): DemoRecord[] {
  const now = Date.now();
  const iso = (offsetMs: number) => new Date(now + offsetMs).toISOString();
  return [
    {
      broadcast_id: 103,
      status: "scheduled",
      target: "active",
      channels: ["telegram", "email"],
      texts: {
        ru: "Напоминаем о технических работах сегодня ночью. Доступ к сервису может кратковременно прерываться.",
        en: "Scheduled maintenance is planned for tonight. Service may be briefly interrupted.",
      },
      email_subjects: { ru: "Технические работы", en: "Scheduled maintenance" },
      buttons: [
        {
          kind: "url",
          label: "Статус сервиса",
          labels: {},
          url: "https://status.example.com",
          promo_code: "",
          section: "",
        },
      ],
      scheduled_at: iso(3_600_000),
      created_at: iso(-600_000),
      started_at: null,
      finished_at: null,
      updated_at: iso(-600_000),
      recipient_count: 0,
      total_deliveries: 0,
      successful_deliveries: 0,
      failed_deliveries: 0,
      telegram_sent: 0,
      telegram_failed: 0,
      email_sent: 0,
      email_failed: 0,
      last_error: null,
    },
    {
      broadcast_id: 102,
      status: "running",
      target: "all",
      channels: ["telegram", "email"],
      texts: {
        ru: "Летнее обновление уже доступно. Откройте приложение и посмотрите, что изменилось!",
      },
      email_subjects: { ru: "Летнее обновление" },
      buttons: [],
      scheduled_at: iso(-120_000),
      created_at: iso(-300_000),
      started_at: iso(-120_000),
      finished_at: null,
      updated_at: iso(-10_000),
      recipient_count: 1280,
      total_deliveries: 1766,
      successful_deliveries: 618,
      failed_deliveries: 3,
      telegram_sent: 472,
      telegram_failed: 2,
      email_sent: 146,
      email_failed: 1,
      last_error: null,
    },
    {
      broadcast_id: 101,
      status: "completed_with_errors",
      target: "expired",
      channels: ["telegram"],
      exclude_blocked_telegram: true,
      texts: {
        ru: "Ваша подписка закончилась. Продлите её в мини-приложении, чтобы снова подключиться.",
      },
      email_subjects: {},
      buttons: [
        {
          kind: "webapp_section",
          label: "",
          labels: {},
          url: "",
          promo_code: "",
          section: "plans",
        },
      ],
      scheduled_at: iso(-86_400_000),
      created_at: iso(-90_000_000),
      started_at: iso(-86_400_000),
      finished_at: iso(-86_340_000),
      updated_at: iso(-86_340_000),
      recipient_count: 311,
      total_deliveries: 311,
      successful_deliveries: 306,
      failed_deliveries: 5,
      telegram_sent: 306,
      telegram_failed: 5,
      email_sent: 0,
      email_failed: 0,
      last_error: null,
    },
  ];
}

export function demoBroadcasts(): DemoRecord[] {
  if (!demoBroadcastsState) demoBroadcastsState = initialDemoBroadcasts();
  return demoBroadcastsState;
}

export function setDemoBroadcasts(next: DemoRecord[]): void {
  demoBroadcastsState = next;
}
