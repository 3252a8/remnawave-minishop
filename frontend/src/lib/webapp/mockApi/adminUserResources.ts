import { DEV_MOCK } from "../previewMock.js";
import { isTrialSubscription, isUnpaidSubscription } from "../subscriptionSources.js";
import { jsonBody } from "../demoMockRuntime";
import { demoUserPlatforms } from "./adminBroadcasts";
import type { CloneFn, DemoAdminUser, DemoUserDetail } from "./dataset";
import { demoRegisteredDevices } from "./users";

export function adminUserResourceDemoResponse(
  resource: string,
  action: string | undefined,
  detail: DemoUserDetail,
  user: DemoAdminUser | undefined,
  maxDevices: number | null,
  options: RequestInit,
  clone: CloneFn
) {
  const method = (options.method || "GET").toUpperCase();
  if (resource === "referral-preference" && method === "PATCH") {
    const choice = jsonBody(options).choice;
    if (user?.is_banned || (choice !== "days" && choice !== "balance"))
      return { ok: false, error: "referral_choice_disabled" };
    detail.referral = { ...(detail.referral || {}), reward_choice: choice };
    if (Number(DEV_MOCK.data.user?.user_id) === Number(user?.user_id))
      DEV_MOCK.data.referral.reward_choice = choice;
    return { ok: true, choice };
  }
  if (resource === "subscription-suspension" && method === "POST") {
    const body = jsonBody(options);
    const sub = detail.suspended_subscription ?? detail.active_subscription;
    if (user?.is_banned) return { ok: false, error: "account_banned" };
    if (!sub || body.subscription_id !== sub.subscription_id) {
      return { ok: false, error: "subscription_not_current" };
    }
    if (body.suspended && !sub.suspended_at) {
      sub.suspended_at = new Date().toISOString();
      sub.is_active = false;
      sub.status_from_panel = "DISABLED";
      detail.suspended_subscription = sub;
      delete detail.active_subscription;
    } else if (!body.suspended && typeof sub.suspended_at === "string") {
      const duration = Date.now() - Date.parse(sub.suspended_at);
      if (typeof sub.end_date === "string")
        sub.end_date = new Date(Date.parse(sub.end_date) + duration).toISOString();
      sub.is_active = true;
      sub.status_from_panel = "ACTIVE";
      sub.suspended_at = null;
      detail.suspended_subscription = null;
      detail.active_subscription = sub;
    }
    if (Array.isArray(detail.subscriptions)) {
      detail.subscriptions = detail.subscriptions.map((row) =>
        row.subscription_id === sub.subscription_id ? { ...row, ...sub } : row
      );
    }
    return { ok: true, subscription: clone(sub) };
  }
  if (resource === "offline-payment" && method === "POST") {
    const body = jsonBody(options);
    const sub = detail.active_subscription;
    const days = Number(body.period_days || 0);
    if (!days) {
      if (!sub) return { ok: false, error: "no_active_subscription" };
      if (isTrialSubscription(sub)) return { ok: false, error: "trial_requires_extension" };
      if (!isUnpaidSubscription(sub)) return { ok: false, error: "subscription_already_paid" };
    } else if (sub && typeof sub.end_date === "string") {
      const base = Math.max(Date.parse(sub.end_date), Date.now());
      sub.end_date = new Date(base + days * 86_400_000).toISOString();
    }
    if (sub && (isUnpaidSubscription(sub) || isTrialSubscription(sub))) {
      sub.provider = "offline";
      sub.promo_code = null;
      sub.promo_code_id = null;
      sub.is_trial = false;
      sub.status_from_panel = "ACTIVE";
    }
    return {
      ok: true,
      offline_payment: {
        payment_id: 900_000 + Math.floor(Math.random() * 1000),
        amount: Number(body.amount || 0),
        currency: "RUB",
        days,
        extended: days > 0,
        subscription: sub ? clone(sub) : null,
      },
    };
  }
  if (resource === "note") {
    if (!user?.panel_user_uuid) return { ok: false, error: "panel_user_not_found" };
    const note = String(detail.panel_note || "");
    if (method === "GET") return { ok: true, note };
    if (method === "PUT") {
      const body = jsonBody(options);
      if (body.previous_note !== note) return { ok: false, error: "note_conflict" };
      detail.panel_note = String(body.note || "");
      return { ok: true, note: detail.panel_note };
    }
    return { ok: false, error: "method_not_allowed" };
  }
  if (resource === "hwid-devices") {
    const devices = demoRegisteredDevices(detail);
    if (!action && method === "GET") return { ok: true, devices: clone(devices) };
    if (action === "edit" && method === "PUT") {
      const body = jsonBody(options);
      const device = devices.find((row) => row.token === body.device_token);
      if (!device) return { ok: false, error: "device_not_found" };
      if (
        (device.custom_name ?? "") !== body.previous_name ||
        (device.admin_note ?? "") !== body.previous_note
      )
        return { ok: false, error: "device_edit_conflict" };
      device.default_name ||= device.display_name;
      device.custom_name = String(body.name ?? "").trim() || null;
      device.display_name = device.custom_name || device.default_name;
      device.admin_note = String(body.note ?? "").trim();
      return { ok: true, ...clone(device) };
    }
    if (method !== "POST") return { ok: false, error: "method_not_allowed" };
    if (action === "disconnect") {
      const token = jsonBody(options).device_token;
      const index = devices.findIndex((device) => device.token === token);
      if (index < 0) return { ok: false, error: "device_not_found" };
      devices.splice(index, 1);
    } else if (action === "reset") {
      devices.length = 0;
    } else {
      return { ok: false, error: "not_found" };
    }
    detail.hwid_devices = {
      current_devices: devices.length,
      max_devices: maxDevices,
    };
    return { ok: true };
  }
  if (resource === "broadcast-audiences") {
    const targets = user?.is_banned
      ? []
      : [
          "all",
          detail.active_subscription ? "active" : "inactive",
          ...demoUserPlatforms(detail).keys(),
        ];
    const existing = detail.broadcast_audience_exclusions;
    const excluded = new Set(Array.isArray(existing) ? existing.map(String) : []);
    if (method === "PATCH") {
      const { action, target } = jsonBody(options);
      if (action === "exclude" && typeof target === "string") excluded.add(target);
      if (action === "include" && typeof target === "string") excluded.delete(target);
      if (action === "exclude_all") targets.forEach((name) => excluded.add(name));
      if (action === "reset") excluded.clear();
      detail.broadcast_audience_exclusions = [...excluded];
      return { ok: true, excluded: [...excluded] };
    }
    return { ok: true, targets, excluded: [...excluded] };
  }
  return undefined;
}
