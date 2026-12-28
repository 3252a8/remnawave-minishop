/**
 * The customer the theme editor's preview draws (`builderPreview.svelte.ts`): the data
 * the cabinet loaded, rewritten as a real customer in that state would have it — the
 * subscription ending, over, a trial or the traffic spent. Only the preview's copy of
 * the data changes: nothing is sent and nothing is saved. Every view of the cabinet
 * (the cards, the buttons, the bars and the shell's `data-sub` / `data-traffic`)
 * follows from these data, as for a real customer.
 *
 * The fields of a subscription that is not active are the demo's (`?mock=inactive`,
 * `previewMock/scenarios.ts`): one set for both.
 */
import { SUBSCRIPTION_EXPIRING_MS } from "$lib/theme/shellStates";

type Data = Record<string, unknown>;

/** The states the switch over the preview offers; "" is the data as they are. */
export const PREVIEW_CUSTOMER_STATES = [
  "",
  "expiring",
  "inactive",
  "trial",
  "depleted",
  "devices_reached",
  "devices_unlimited",
  "devices_none",
  "bonuses_none",
  "gift_opened",
] as const;
export type PreviewCustomerState = (typeof PREVIEW_CUSTOMER_STATES)[number];

const HOUR = 3_600_000;
const DAY = 24 * HOUR;
const GB = 1024 ** 3;
/** How long ago the device the views offer to disconnect was used. */
const IDLE_DAYS = 26;

/** A subscription that is not active: no access, no traffic, no link to connect. */
export const INACTIVE_SUBSCRIPTION_FIELDS = {
  active: false,
  status: "INACTIVE",
  end_date_text: "",
  days_left: 0,
  config_link: null,
  connect_url: null,
  panel_short_uuid: "",
  install_share_token: "",
  install_share_url: "",
  traffic_used: "0 B",
  traffic_limit: "0 GB",
  traffic_used_bytes: 0,
  traffic_limit_bytes: 0,
  premium_used_bytes: 0,
  premium_limit_bytes: 0,
  premium_is_limited: false,
} as const;

function record(value: unknown): Data {
  return value && typeof value === "object" && !Array.isArray(value) ? (value as Data) : {};
}

const pad = (value: number) => String(value).padStart(2, "0");
/** As the server writes an end: «dd.mm.yyyy HH:MM», in the viewer's time. */
function endText(ms: number): string {
  const date = new Date(ms);
  return (
    `${pad(date.getDate())}.${pad(date.getMonth() + 1)}.${date.getFullYear()} ` +
    `${pad(date.getHours())}:${pad(date.getMinutes())}`
  );
}

function ending(ms: number, now: number): Data {
  return {
    end_date: new Date(ms).toISOString(),
    end_date_text: endText(ms),
    days_left: Math.max(0, Math.ceil((ms - now) / DAY)),
  };
}

/**
 * When a subscription «ending soon» ends: within a day, where the core says «Ending
 * soon!» and counts down, and within the theme's own threshold of the shell's state.
 */
export function expiringEndMs(now: number, expiringMs: number = SUBSCRIPTION_EXPIRING_MS): number {
  return now + Math.max(HOUR, Math.min(22 * HOUR, expiringMs - HOUR));
}

function gb(value: number): string {
  return `${Number.isInteger(value) ? value : value.toFixed(1)} GB`;
}

/** «Bonuses» has states of its own: they say nothing of the subscription. */
const isBonusState = (state: PreviewCustomerState) =>
  state === "bonuses_none" || state === "gift_opened";

/** The friends of a customer who has invited nobody yet. */
const NO_FRIENDS = {
  invited_count: 0,
  purchased_count: 0,
  received_bonus_days: null,
  received_bonus_since: null,
  received_reward_totals: null,
} as const;

/** The gifts of a customer in `state`: none, or every one opened by its recipient. */
export function previewGifts<T extends object>(
  gifts: readonly T[],
  state: PreviewCustomerState
): readonly T[] {
  if (state === "bonuses_none") return [];
  if (state !== "gift_opened") return gifts;
  const now = new Date().toISOString();
  return gifts.map((gift) => ({
    ...gift,
    status: "activated",
    activated_at: record(gift).activated_at || now,
    link: null,
    telegram_link: null,
  }));
}

/** The subscription of a customer in `state`, from the one the data have. */
export function previewSubscription(
  subscription: unknown,
  state: PreviewCustomerState,
  settings: unknown,
  now: number,
  expiringMs?: number
): Data {
  const sub = record(subscription);
  // The limit of the devices is a state of their own list (`previewDevicesData`).
  if (!state || state === "devices_reached" || state === "devices_none" || isBonusState(state))
    return sub;
  if (state === "devices_unlimited")
    return {
      ...sub,
      max_devices: 0,
      can_topup_devices: false,
      device_topup_unavailable_reason: "",
    };
  if (state === "inactive") {
    // Was paid, has ended two days ago.
    const ended = now - 2 * DAY;
    return {
      ...sub,
      ...INACTIVE_SUBSCRIPTION_FIELDS,
      status: "EXPIRED",
      end_date: new Date(ended).toISOString(),
      remaining_text: "",
      auto_renew_enabled: false,
    };
  }
  const active = sub.active ? sub : { ...sub, active: true, status: "ACTIVE" };
  if (state === "expiring")
    return {
      ...active,
      ...ending(expiringEndMs(now, expiringMs), now),
      auto_renew_enabled: false,
    };
  if (state === "trial") {
    const options = record(settings);
    const days = Number(options.trial_duration_days) || 3;
    const limitGb = Number(options.trial_traffic_limit_gb) || 10;
    const usedGb = Math.round(limitGb * 0.3 * 10) / 10;
    return {
      ...active,
      ...ending(now + days * DAY, now),
      is_trial: true,
      provider: "trial",
      status_from_panel: "TRIAL",
      traffic_used: gb(usedGb),
      traffic_limit: gb(limitGb),
      traffic_used_bytes: Math.round(usedGb * GB),
      traffic_limit_bytes: limitGb * GB,
      can_topup_traffic: false,
      can_topup_regular_traffic: false,
      can_topup_premium_traffic: false,
      can_topup_devices: false,
      device_topup_unavailable_reason: "trial_subscription",
      auto_renew_enabled: false,
      auto_renew_available: false,
      auto_renew_can_enable: false,
    };
  }
  // The traffic spent: all of the limit used (a limit of the demo's size where none).
  const limitBytes =
    Number(active.traffic_limit_bytes) > 0 ? Number(active.traffic_limit_bytes) : 150 * GB;
  const limitText = Number(active.traffic_limit_bytes) > 0 ? active.traffic_limit : gb(150);
  return {
    ...active,
    traffic_used: limitText,
    traffic_limit: limitText,
    traffic_used_bytes: limitBytes,
    traffic_limit_bytes: limitBytes,
  };
}

/**
 * A subscription without a paid period (a gift, a grant, the demo) has no bar of the term
 * to show: the preview gives it one, a third of it gone.
 */
function withPaidPeriod(data: Data): Data {
  const sub = record(data.subscription);
  if (!sub.active || sub.is_trial || Number(sub.last_paid_duration_days) > 0) return data;
  const period = Math.max(30, Math.ceil(Number(sub.days_left || 0) * 1.5));
  return { ...data, subscription: { ...sub, last_paid_duration_days: period } };
}

/**
 * A customer who cannot buy more places has no button for them, and the owner of a theme
 * would look for it in vain: the preview shows it to every one with a paid subscription,
 * marked as an example (`device_topup_example`, DevicesScreen.svelte).
 */
function withDeviceTopup(data: Data): Data {
  const sub = record(data.subscription);
  if (!sub.active || sub.is_trial || sub.can_topup_devices) return data;
  return {
    ...data,
    subscription: { ...sub, can_topup_devices: true, device_topup_example: true },
  };
}

/** The data of the cabinet with the customer in `state`; the same data for "". */
export function previewCustomerData<T>(
  data: T,
  state: PreviewCustomerState,
  now: number,
  expiringMs?: number
): T {
  if (!data || typeof data !== "object") return data;
  const source = withPaidPeriod(data as Data);
  if (!state) return withDeviceTopup(source) as T;
  if (state === "bonuses_none")
    return withDeviceTopup({
      ...source,
      referral: { ...record(source.referral), ...NO_FRIENDS },
    }) as T;
  const settings = record(source.settings);
  const shown = {
    ...source,
    subscription: previewSubscription(source.subscription, state, settings, now, expiringMs),
    // A customer who has had a subscription is offered no trial.
    settings: state === "inactive" ? { ...settings, trial_available: false } : settings,
  };
  return (state === "devices_unlimited" ? shown : withDeviceTopup(shown)) as T;
}

/**
 * The list of devices of a customer in `state`: none when the subscription has ended or
 * nothing is connected yet, as many as the limit — the last of them long unused —, or no limit.
 */
export function previewDevicesData<T>(
  devices: T,
  state: PreviewCustomerState,
  now: number = Date.now()
): T {
  if (!devices || typeof devices !== "object") return devices;
  const data = devices as Data;
  if (state === "inactive")
    return { ...data, current_devices: 0, max_devices: 0, devices: [] } as T;
  if (state === "devices_none") return { ...data, current_devices: 0, devices: [] } as T;
  if (state === "devices_unlimited") return { ...data, max_devices: 0 } as T;
  if (state === "devices_reached") {
    const list = Array.isArray(data.devices) ? (data.devices as Data[]) : [];
    const count = list.length;
    if (!count) return devices;
    const at = now - IDLE_DAYS * DAY;
    const idle = {
      last_connected_at: new Date(at).toISOString(),
      last_connected_at_text: endText(at),
    };
    return {
      ...data,
      current_devices: count,
      max_devices: count,
      devices: list.map((device, index) =>
        count > 1 && index === count - 1 ? { ...device, ...idle } : device
      ),
    } as T;
  }
  return devices;
}
