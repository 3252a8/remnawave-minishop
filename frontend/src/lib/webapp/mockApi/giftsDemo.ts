import type { components } from "$lib/api/openapi.generated.js";
import type { GiftView } from "../gifts.svelte.js";
import { demoUserBrief } from "./adminLists";
import { DATASET, type DemoRecord } from "./dataset";
import { DEV_MOCK } from "../previewMock.js";
import { jsonBody } from "../demoMockRuntime.js";
import { PAYMENT_PROVIDER_DEMO_METHODS } from "../previewMock/paymentProviders";

/** The links of the demo: an anonymous gift, and one whose buyer allowed the name. */
const ANONYMOUS = "R".repeat(43);
const NAMED = "N".repeat(43);
const SENDER = "Анна";
const gift = (id: number, status = "ready", token = ANONYMOUS): GiftView => ({
  gift_id: id,
  payment_id: id,
  status,
  tariff_title: "Premium",
  duration_days: 90,
  devices: 5,
  regular_limit_gb: 250,
  premium_limit_gb: 50,
  premium_unlimited: false,
  created_at: "2026-09-05T12:00:00Z",
  activated_at: status === "activated" ? "2026-09-05T13:00:00Z" : null,
  activation_end_at: null,
  link: status === "ready" ? `https://example.com/?gift=${token}` : null,
  telegram_link: status === "ready" ? `https://t.me/minishop_demo_bot?start=gift_${token}` : null,
  owned: true,
  claimed_by_me: false,
  conflict: "",
  bonus_days: 7,
  regular_bonus_gb: 10,
  premium_bonus_gb: 0,
  recipient_email: "friend@example.com",
  delivery_status: "sent",
  delivered_at: "2026-09-05T12:01:00Z",
  extends_subscription: false,
  sender_name: null,
});
let gifts = [gift(4101), gift(4100, "activated")];
/** Of every kind (`?gift_demo=several`): a long name, one opened, one taken back. */
const several = [
  gift(4204, "revoked"),
  { ...gift(4203, "activated"), tariff_title: "Стандарт", duration_days: 30, bonus_days: 0 },
  {
    ...gift(4202),
    tariff_title: "Семейный безлимитный для всей семьи",
    devices: 0,
    regular_limit_gb: 0,
    premium_unlimited: true,
    delivery_status: "failed",
  },
  { ...gift(4201, "activating"), recipient_email: null },
  gift(4200, "activated"),
];
const claimed = new Set<string>();
let nextId = 4200;
type AdminGift = components["schemas"]["AdminGiftView"];
const adminCreated: AdminGift[] = [];
const adminRequests = new Map<string, AdminGift>();
export function adminGiftDemoStats() {
  return { admin_gifts_count: 12 + adminCreated.length, admin_gifts_activated_count: 8 };
}
type GiftPerson<Side extends "purchaser" | "recipient"> = Pick<
  AdminGift,
  Side | `${Side}_id` | `${Side}_minishop_id` | `${Side}_label`
>;
/** A person of the demo shop, so a gift opens a real card and shows a photo. */
function giftPerson<Side extends "purchaser" | "recipient">(
  side: Side,
  index: number | null
): GiftPerson<Side> {
  const users = DATASET.adminUsers || [];
  const found = index === null ? undefined : users[index % users.length];
  const person = demoUserBrief(found?.user_id) as AdminGift["purchaser"];
  return {
    [side]: person,
    [`${side}_id`]: person?.user_id ?? null,
    [`${side}_minishop_id`]: person?.minishop_id ?? null,
    [`${side}_label`]: person?.username || person?.email || person?.first_name || "",
  } as GiftPerson<Side>;
}
function adminGiftRows(): AdminGift[] {
  return Array.from({ length: 57 }, (_, index) => ({
    ...gift(4101 - index, index % 2 ? "activated" : "ready"),
    payment_transaction_id: null,
    link: null,
    telegram_link: null,
    created_at: new Date(Date.UTC(2026, 8, 5) - index * 3600000).toISOString(),
    tariff_title: index % 3 ? "Premium" : "Standard",
    ...giftPerson("purchaser", index),
    ...giftPerson("recipient", index % 2 ? index + 60 : null),
    amount: index === 2 ? 0 : 1090 + index * 10,
    total_amount: index === 2 ? 0 : 1490 + index * 10,
    currency: "RUB",
    provider:
      index === 2
        ? "admin_gift"
        : DEV_MOCK.data.payment_provider_demo
          ? PAYMENT_PROVIDER_DEMO_METHODS[index % PAYMENT_PROVIDER_DEMO_METHODS.length].id
          : "yookassa",
    payment_status: "succeeded",
    user_balance_amount: index === 2 ? 0 : 250,
    partner_balance_amount: index === 2 ? 0 : 150,
    discount_amount: index === 2 ? 0 : 160,
    promo_code_id: index === 2 ? null : 14,
    delivery_attempts: 1,
    balance_enabled: DEV_MOCK.config.userBalanceEnabled !== false,
  }));
}

export function giftsDemoResponse(path: string, options: RequestInit, fullPath = path): unknown {
  const demo = new URLSearchParams(window.location.search).get("gift_demo");
  const demoGiftsEnabled =
    DEV_MOCK.config.giftsEnabled !== false && !["disabled", "disabled-empty"].includes(demo || "");
  if (path === "/gifts" && demo === "loading") return new Promise(() => {});
  if (path === "/gifts" && demo === "error") throw new Error("Gift list unavailable");
  if (/^\/admin\/payments\/\d+$/.test(path)) {
    const row = [...adminCreated, ...adminGiftRows()].find(
      (item) => item.provider === "admin_gift" && item.payment_id === Number(path.split("/").pop())
    );
    if (row)
      return {
        ok: true,
        payment: {
          payment_id: row.payment_id,
          user_id: row.purchaser_id,
          user_label: row.purchaser_label,
          provider: "admin_gift",
          funding_source: "admin_grant",
          amount: 0,
          currency: row.currency,
          status: "succeeded",
          created_at: row.created_at,
          fulfilled_at: row.created_at,
          fulfilled_by_admin_id: row.purchaser_id,
          fulfillment_source: "admin",
          subscription_duration_days: row.duration_days,
          subscription_duration_months: null,
          tariff_key: "standard",
          sale_mode: `subscription@standard|d${row.duration_days}|gift`,
          checkout_total_amount: 0,
          checkout_base_amount: 0,
          checkout_discount_amount: 0,
          user_balance_amount: 0,
          partner_balance_amount: 0,
          promo_code_id: null,
          can_manual_finalize: false,
          can_reverse: false,
          purchases: [],
        },
      };
  }
  if (path === "/admin/gifts/options")
    return {
      ok: true,
      currency: "RUB",
      email_available: true,
      plans: (DEV_MOCK.data.plans as DemoRecord[])
        .filter((p) => !p.sale_mode || p.sale_mode === "subscription")
        .map((p) => ({
          ...p,
          effective_hwid_device_limit: p.effective_hwid_device_limit ?? p.hwid_device_limit ?? 5,
        })),
    };
  if (path === "/admin/gifts" && options.method === "POST") {
    const body = jsonBody(options);
    const previous = adminRequests.get(String(body.request_id));
    if (previous) return { ok: true, gift: previous };
    const plan = (DEV_MOCK.data.plans as DemoRecord[]).find((p) => String(p.id) === body.plan_id);
    if (!plan) return { ok: false, error: "invalid_plan" };
    const addons = (body.checkout_addons || {}) as DemoRecord;
    const created: AdminGift = {
      ...adminGiftRows()[2],
      ...gift(++nextId),
      tariff_title: String(plan.tariff_name || plan.title),
      duration_days: Number(plan.duration_days || Number(plan.months) * 30),
      created_at: new Date().toISOString(),
      activated_at: null,
      recipient_id: null,
      recipient_label: "",
      purchaser_id: 1,
      purchaser_label: "admin",
      amount: 0,
      total_amount: 0,
      currency: String(plan.currency || "RUB"),
      provider: "admin_gift",
      payment_transaction_id: null,
      user_balance_amount: 0,
      partner_balance_amount: 0,
      discount_amount: 0,
      promo_code_id: null,
      bonus_days: 0,
      regular_bonus_gb: 0,
      devices:
        Number(plan.effective_hwid_device_limit ?? plan.hwid_device_limit ?? 5) +
        Number(addons.device_count || 0),
      regular_limit_gb: Number(addons.regular_limit_gb ?? plan.monthly_gb ?? 0),
      premium_limit_gb: Number(addons.premium_limit_gb ?? plan.premium_monthly_gb ?? 0),
      recipient_email: String(body.recipient_email || "") || null,
      delivery_status: body.recipient_email ? "pending" : "not_requested",
      delivered_at: null,
      delivery_attempts: 0,
    };
    adminCreated.unshift(created);
    adminRequests.set(String(body.request_id), created);
    return { ok: true, gift: created };
  }
  if (/^\/admin\/gifts\/\d+$/.test(path)) {
    const row = [...adminCreated, ...adminGiftRows()].find(
      (item) => item.gift_id === Number(path.split("/").pop())
    );
    return row
      ? {
          ok: true,
          gift: {
            ...row,
            link:
              row.provider === "admin_gift" && row.status === "ready"
                ? row.link || `https://example.com/?gift=${"R".repeat(43)}`
                : null,
            telegram_link:
              row.provider === "admin_gift" && row.status === "ready"
                ? row.telegram_link || `https://t.me/minishop_demo_bot?start=gift_${"R".repeat(43)}`
                : null,
          },
        }
      : { ok: false, error: "gift_unavailable" };
  }
  if (/^\/admin\/gifts\/\d+\/revoke$/.test(path)) {
    const giftId = Number(path.split("/")[3]);
    const row = [...adminCreated, ...adminGiftRows()].find((item) => item.gift_id === giftId);
    if (!row || row.status !== "ready" || row.payment_status !== "succeeded")
      return { ok: false, error: "gift_revoke_unavailable" };
    const revoked = { ...row, status: "revoked", link: null, telegram_link: null };
    const createdIndex = adminCreated.findIndex((item) => item.gift_id === giftId);
    if (createdIndex >= 0) adminCreated[createdIndex] = revoked;
    return { ok: true, gift: revoked };
  }
  if (path === "/admin/gifts") {
    const params = new URLSearchParams(fullPath.split("?")[1] || "");
    const rows = [...adminCreated, ...adminGiftRows()]
      .filter(
        (item) =>
          !params.get("source") ||
          (item.provider === "admin_gift" ? "admin" : "purchase") === params.get("source")
      )
      .filter((item) => !params.get("status") || item.status === params.get("status"))
      .filter(
        (item) =>
          !params.get("q") ||
          JSON.stringify(item)
            .toLowerCase()
            .includes(String(params.get("q")).toLowerCase())
      );
    const [key, direction] = (params.get("sort") || "date_desc").split("_");
    const fields: Record<string, keyof (typeof rows)[number]> = {
      id: "gift_id",
      buyer: "purchaser_label",
      recipient: "recipient_label",
      tariff: "tariff_title",
      amount: "total_amount",
      provider: "provider",
      status: "status",
      date: "created_at",
    };
    const field = fields[key] || "gift_id";
    rows.sort(
      (a, b) =>
        (typeof a[field] === "number"
          ? Number(a[field]) - Number(b[field])
          : String(a[field]).localeCompare(String(b[field]))) * (direction === "asc" ? 1 : -1)
    );
    const page = Number(params.get("page") || 0);
    return { ok: true, gifts: rows.slice(page * 25, (page + 1) * 25), total: rows.length };
  }
  if (path === "/gifts")
    return {
      ok: true,
      enabled: demoGiftsEnabled,
      gifts:
        demo === "empty" || demo === "disabled-empty"
          ? []
          : demo === "one"
            ? gifts.slice(0, 1)
            : demo === "several" || demo === "three"
              ? several.slice(0, demo === "three" ? 3 : undefined)
              : gifts.map((item) =>
                  demo === "email-failed" && item.status === "ready"
                    ? { ...item, delivery_status: "failed", delivered_at: null }
                    : item
                ),
    };
  if (path === "/gifts/options")
    return {
      ok: true,
      email_available: demo !== "no-email",
      enabled: demoGiftsEnabled && demo !== "disabled",
      sender_name: demo === "no-name" ? null : String(DEV_MOCK.data.user?.first_name || SENDER),
      plans: (DEV_MOCK.data.plans as DemoRecord[]).filter(
        (plan) => !plan.sale_mode || plan.sale_mode === "subscription"
      ),
    };
  if (path === "/payments" && jsonBody(options).gift) {
    if (!demoGiftsEnabled || demo === "disabled")
      return { ok: false, error: "gift_purchase_unavailable" };
    const body = jsonBody(options);
    const plan = (DEV_MOCK.data.plans as DemoRecord[]).find(
      (item) =>
        item.tariff_key === body.tariff_key &&
        Number(item.duration_days || Number(item.months) * 30) ===
          Number(body.duration_days || Number(body.months) * 30)
    );
    const created = {
      ...gift(++nextId, "ready", body.gift_show_sender ? NAMED : ANONYMOUS),
      tariff_title: String(plan?.tariff_name || "Premium"),
      duration_days: Number(body.duration_days || Number(body.months) * 30 || 90),
      recipient_email: String(body.gift_recipient_email || "") || null,
      delivery_status: body.gift_recipient_email ? "pending" : "not_requested",
      delivered_at: null,
      bonus_days: body.promo_code ? 7 : 0,
      regular_bonus_gb: 0,
    };
    if (demo === "pending")
      return {
        ok: true,
        action: "invoice_sent",
        payment_id: created.payment_id,
        payment_url: "https://example.com/payment",
      };
    gifts = [created, ...gifts];
    return { ok: true, action: "completed", paid: true, payment_id: created.payment_id };
  }
  if (path.startsWith("/payments/42"))
    return {
      ok: true,
      paid: demo !== "pending",
      status: demo === "pending" ? "pending" : "succeeded",
    };
  if (path === "/gifts/preview" || path === "/gifts/claim") {
    const token = String(jsonBody(options).token || "");
    if (token.startsWith("X")) return { ok: false, error: "gift_not_found" };
    if (path === "/gifts/claim") {
      if (token.startsWith("F")) return { ok: false, error: "gift_activation_retry" };
      if (token.startsWith("T"))
        return new Promise((resolve) =>
          window.setTimeout(() => {
            claimed.add(token);
            resolve({ ok: true });
          }, 3000)
        );
      claimed.add(token);
      return { ok: true };
    }
    const status =
      token.startsWith("U") || token.startsWith("A") || claimed.has(token)
        ? "activated"
        : token.startsWith("V")
          ? "revoked"
          : "ready";
    return {
      ok: true,
      gift: {
        ...gift(5100, status),
        owned: token.startsWith("O"),
        extends_subscription: token.startsWith("E"),
        sender_name: token.startsWith("N") ? SENDER : null,
        recipient_email: null,
        delivery_status: null,
        link: null,
        telegram_link: null,
        claimed_by_me: token.startsWith("A") || claimed.has(token),
        conflict: token.startsWith("C")
          ? "gift_tariff_conflict"
          : token.startsWith("M")
            ? "gift_recurring_conflict"
            : "",
      },
    };
  }
  return undefined;
}
