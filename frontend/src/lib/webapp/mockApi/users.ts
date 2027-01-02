import { demoMinishopId } from "../demoIdentities.js";
import { isTrialSubscription, isUnpaidSubscription } from "../subscriptionSources.js";
import { withDemoAvatar, withDemoAvatarDetail, withDemoAvatarTicket } from "../demoAvatars.js";
import { compareNullableDate, paged, stringDate } from "../demoMockRuntime.js";
import {
  DATASET,
  type DemoAdminUser,
  type DemoRecord,
  type DemoTicket,
  type DemoUserDetail,
} from "./dataset";
import { demoSupportTickets } from "./state";
import {
  demoSubscriptionRows as demoSubscriptions,
  isDemoActiveSubscription,
  demoSubscriptionPlan,
  demoTariffOptions,
  demoHasUnmappedActiveSubscription,
} from "./subscriptionPlans";
import { USERS_EXTENSION_FILTER_QUERY_PARAM } from "$lib/admin/usersRouteFilters";
import { subscriptionPlanFilter } from "$lib/admin/subscriptionPlans";
import type { UserSource } from "$lib/admin/userSources";
import { demoPartnerRelationships } from "./partnerProgram";

export function userName(user: DemoRecord | null | undefined): string {
  const record = (user || {}) as DemoAdminUser;
  return (
    [record.first_name, record.last_name].filter(Boolean).join(" ").trim() ||
    record.username ||
    record.email ||
    String(record.minishop_id || "")
  );
}

function demoUserSeed(user: DemoAdminUser | null | undefined): number {
  return Math.abs(Number(user?.user_id || user?.telegram_id || 0)) || 1;
}

/** Where a demo user came from, with the server's precedence: partner, invitation, ad. */
export function demoUserSource(user: DemoAdminUser): UserSource {
  const seed = demoUserSeed(user) % 10;
  if (seed === 0) return "partner";
  if (user.referred_by_id != null) return "invited";
  return seed < 3 ? "ad" : "self";
}

function demoFutureIso(user: DemoAdminUser, offsetDays = 30): string {
  const seed = demoUserSeed(user);
  const base = Date.parse(user?.registration_date || "") || Date.UTC(2026, 0, 1);
  return new Date(base + (offsetDays + (seed % 180)) * 86400000).toISOString();
}

export function withDemoAdminUserMetrics(user: DemoAdminUser): DemoAdminUser {
  const seed = demoUserSeed(user);
  const paymentsCount =
    user.payments_count ?? (user.panel_status === "bot_only" ? 0 : Math.max(1, seed % 9));
  const paymentsTotal =
    user.payments_total_amount ?? Number(paymentsCount) * (290 + (seed % 11) * 75);
  const invitedCount = user.invited_users_count ?? (seed % 5 === 0 ? seed % 8 : seed % 3);
  const subscriptionExpiresAt =
    user.subscription_expires_at ??
    user.panel_status_expired_at ??
    (user.panel_status === "active" ? demoFutureIso(user, 45) : null);

  return {
    ...user,
    minishop_id: demoMinishopId(user.user_id, user.minishop_id),
    payments_total_amount: paymentsTotal,
    payments_count: paymentsCount,
    payments_currency: user.payments_currency || "RUB",
    invited_users_count: invitedCount,
    subscription_expires_at: subscriptionExpiresAt,
    subscription_plan: demoSubscriptionPlan(user),
  };
}

export function withDemoAvatars(users: DemoAdminUser[], size = 96): DemoAdminUser[] {
  return (users || []).map((user) => withDemoAvatar(user, size) as DemoAdminUser);
}

export function demoAdminUserById(userId: unknown): DemoAdminUser | undefined {
  return (DATASET.adminUsers || []).find(
    (user) => user.minishop_id === String(userId) || Number(user.user_id) === Number(userId)
  );
}

export function demoInviteesForUser(userId: unknown): DemoAdminUser[] {
  return (DATASET.adminUsers || [])
    .filter((user) => Number(user.referred_by_id) === Number(userId))
    .sort((a, b) => stringDate(b.registration_date) - stringDate(a.registration_date));
}

/** Owner and person by their places in the users list: the same families as in `familyDemo.ts`. */
const DEMO_FAMILIES = [
  [7, 10],
  [8, 11],
  [8, 12],
  [9, 13],
] as const;

export function demoFamilyRelationships() {
  const ids = (DATASET.adminUsers || []).map((user) => Number(user.user_id));
  return DEMO_FAMILIES.flatMap(([owner, person]) =>
    ids[owner] && ids[person]
      ? [{ source: ids[owner], target: ids[person], kind: "family" as const }]
      : []
  );
}

function demoDeviceSummary(detail: DemoUserDetail) {
  if (detail.hwid_devices) return detail.hwid_devices;
  const user = detail.user || {};
  const baseLimit = Number(detail.active_subscription?.hwid_device_limit ?? 0);
  const extraDevices = Math.max(0, Number(detail.active_subscription?.extra_hwid_devices ?? 0));
  const maxDevices = baseLimit > 0 ? baseLimit + extraDevices : null;
  const currentDevices = user.panel_user_uuid
    ? Math.min(2 + (demoUserSeed(user) % 3), maxDevices ?? Infinity)
    : 0;
  return { current_devices: currentDevices, max_devices: maxDevices };
}

export function demoRegisteredDevices(detail: DemoUserDetail): DemoRecord[] {
  if (detail.registered_devices) return detail.registered_devices;
  const samples = DATASET.devices?.devices || [];
  const count = samples.length ? demoDeviceSummary(detail).current_devices || 0 : 0;
  detail.registered_devices = Array.from({ length: count }, (_, index) => {
    const sample = samples[index % samples.length];
    return {
      ...sample,
      platform: String(sample.platform_label || "").split(" ")[0],
      token: `${detail.user?.user_id}-${index + 1}`,
      index: index + 1,
      last_connected_at: "2026-05-09T07:00:00Z",
    };
  });
  return detail.registered_devices;
}

export function withDemoReferralSummary(detail: DemoUserDetail): DemoUserDetail {
  if (!detail || typeof detail !== "object") return detail;
  const decorated = withDemoAvatarDetail(detail) as DemoUserDetail;
  const user = decorated.user || {};
  const inviter = user.referred_by_id ? demoAdminUserById(user.referred_by_id) : null;
  const invitees = demoInviteesForUser(user.user_id);
  return {
    ...decorated,
    has_relationships: Boolean(
      inviter ||
      invitees.length ||
      [...demoPartnerRelationships(), ...demoFamilyRelationships()].some(
        (edge) => edge.source === Number(user.user_id) || edge.target === Number(user.user_id)
      )
    ),
    user: withDemoAdminUserMetrics(user),
    hwid_devices: demoDeviceSummary(decorated),
    referral: {
      reward_choice: user.is_banned ? null : "days",
      ...(decorated.referral || {}),
      inviter: inviter
        ? (withDemoAvatar(withDemoAdminUserMetrics(inviter)) as DemoAdminUser)
        : null,
      invitees_total: invitees.length,
    },
  };
}

export function withDemoAvatarTickets(tickets: DemoTicket[], size = 96): DemoTicket[] {
  return (tickets || []).map((ticket) => withDemoAvatarTicket(ticket, size) as DemoTicket);
}

function demoSubscriptionSegment(user: DemoAdminUser): "paid" | "trial" | "free" | null {
  let hasPaid = false;
  let hasTrial = false;
  let hasFree = false;
  for (const subscription of demoSubscriptions(user).filter(isDemoActiveSubscription)) {
    if (isTrialSubscription(subscription)) hasTrial = true;
    else if (isUnpaidSubscription(subscription)) hasFree = true;
    else hasPaid = true;
  }
  if (hasPaid) return "paid";
  if (hasTrial) return "trial";
  if (hasFree) return "free";
  return null;
}

function hasDemoExpiredSubscription(user: DemoAdminUser): boolean {
  return demoSubscriptions(user).some((subscription) => {
    const panelStatus = String(subscription.status_from_panel || "").toLowerCase();
    const hasBlankStatus = !subscription.status_from_panel;
    const hasExpiredEndDate =
      Boolean(subscription.end_date) &&
      stringDate(subscription.end_date as string | null | undefined) <= Date.now();
    return (
      panelStatus === "expired" ||
      (hasBlankStatus && subscription.is_active === false) ||
      hasExpiredEndDate
    );
  });
}

export function filterDemoUsers(params: URLSearchParams): DemoAdminUser[] {
  let out = (DATASET.adminUsers || []).map(withDemoAdminUserMetrics);
  const text = (params.get("q") || params.get("search") || "").trim().toLowerCase();
  const q = text.replace(/^[@#]+/, "");
  const panelId = /^#?[0-9]{1,6}$/.test(text) ? String(Number(q)) : null;
  const owner = panelId && out.find((user) => user.panel_user_uuid === panelId);
  if (owner) {
    out = [owner];
  } else if (q) {
    out = out.filter(
      (user) =>
        (text.includes("-") && user.panel_user_uuid?.toLowerCase() === text) ||
        [
          user.minishop_id,
          user.user_id,
          user.telegram_id,
          user.username,
          user.first_name,
          user.last_name,
          user.email,
          user.panel_username,
        ]
          .filter(Boolean)
          .some((value) => String(value).toLowerCase().includes(q))
    );
  }

  const filter = params.get("filter") || "all";
  const audienceFilter = [
    "active",
    "active_today",
    "referred",
    "active_subscription",
    "inactive_subscription",
    "expired_subscription",
    "paid",
    "trial",
    "free",
  ].includes(filter);
  if (audienceFilter) out = out.filter((user) => !user.is_banned);
  if (filter === "banned") out = out.filter((user) => user.is_banned);
  else if (filter === "active_today") {
    const now = new Date();
    const todayStart = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate());
    out = out.filter((user) => stringDate(user.registration_date) >= todayStart);
  } else if (filter === "referred") out = out.filter((user) => user.referred_by_id != null);
  else if (filter === "active_subscription") {
    out = out.filter((user) => demoSubscriptions(user).some(isDemoActiveSubscription));
  } else if (filter === "inactive_subscription") {
    out = out.filter((user) => !demoSubscriptions(user).some(isDemoActiveSubscription));
  } else if (filter === "expired_subscription") {
    out = out.filter(
      (user) =>
        hasDemoExpiredSubscription(user) && !demoSubscriptions(user).some(isDemoActiveSubscription)
    );
  } else if (filter === "paid" || filter === "trial" || filter === "free") {
    out = out.filter((user) => demoSubscriptionSegment(user) === filter);
  } else if (filter === "unmapped_tariff") {
    out = out.filter(demoHasUnmappedActiveSubscription);
  } else if (filter === "tg_linked") out = out.filter((user) => user.telegram_linked);
  else if (filter === "no_tg") out = out.filter((user) => !user.telegram_linked);
  else if (filter === "email_linked") out = out.filter((user) => Boolean(user.email));
  else if (filter === "no_email") out = out.filter((user) => !user.email);
  else if (filter === "panel_linked") out = out.filter((user) => Boolean(user.panel_user_uuid));

  const panelStatus = params.get("panel_status") || "all";
  const tariffFilter = params.get("tariff_filter") || "all";
  if (tariffFilter !== "all") {
    out = out.filter((user) =>
      tariffFilter === "no_subscription"
        ? !user.subscription_plan
        : Boolean(
            user.subscription_plan &&
            subscriptionPlanFilter(user.subscription_plan) === tariffFilter
          )
    );
  }
  if (panelStatus !== "all") out = out.filter((user) => user.panel_status === panelStatus);

  const premiumTraffic = params.get("premium_traffic") || "all";
  if (premiumTraffic !== "all") {
    out = out.filter((user) => (user.premium_traffic?.state || "none") === premiumTraffic);
  }

  const registeredFrom = params.get("registered_from");
  const registeredTo = params.get("registered_to");
  const expiresFrom = params.get("expires_from");
  const expiresTo = params.get("expires_to");
  const payment = params.get("payments");
  const source = params.get("source");
  const squad = params.get("squad");
  const deviceTerms = [params.get("platform"), params.get("device"), params.get("client")];
  const inRange = (iso: string | null | undefined, from: string | null, to: string | null) => {
    if (!from && !to) return true;
    const day = iso?.slice(0, 10);
    return Boolean(day && (!from || day >= from) && (!to || day <= to));
  };
  out = out.filter((user) => {
    const seed = demoUserSeed(user);
    const device = [
      ["android", "pixel 8", "happ"],
      ["ios", "iphone 15", "rabbithole"],
      ["windows", "thinkpad", "v2rayn"],
    ][seed % 3];
    const squadId = DATASET.panelSquads?.[seed % (DATASET.panelSquads.length || 1)]?.uuid;
    return (
      inRange(user.registration_date, registeredFrom, registeredTo) &&
      inRange(user.subscription_expires_at, expiresFrom, expiresTo) &&
      (!payment || Number(user.payments_count ?? 0) > 0 === (payment === "paid")) &&
      (!source || demoUserSource(user) === source) &&
      (!squad || (Boolean(user.panel_user_uuid) && squadId === squad)) &&
      (!deviceTerms.some(Boolean) ||
        (Boolean(user.panel_user_uuid) &&
          deviceTerms.every(
            (value, index) => !value || device[index].includes(value.toLowerCase())
          )))
    );
  });

  const sort = params.get("sort") || "registered_desc";
  out.sort((a, b) => {
    if (sort === "registered_asc")
      return stringDate(a.registration_date) - stringDate(b.registration_date);
    if (sort === "name_asc") return userName(a).localeCompare(userName(b));
    if (sort === "name_desc") return userName(b).localeCompare(userName(a));
    if (sort === "id_asc")
      return String(a.minishop_id || "").localeCompare(String(b.minishop_id || ""));
    if (sort === "id_desc")
      return String(b.minishop_id || "").localeCompare(String(a.minishop_id || ""));
    if (sort === "premium_ratio_asc")
      return (
        Number(a.premium_traffic?.used_bytes ?? 0) - Number(b.premium_traffic?.used_bytes ?? 0)
      );
    if (sort === "premium_ratio_desc")
      return (
        Number(b.premium_traffic?.used_bytes ?? 0) - Number(a.premium_traffic?.used_bytes ?? 0)
      );
    if (sort === "payments_total_asc")
      return Number(a.payments_total_amount || 0) - Number(b.payments_total_amount || 0);
    if (sort === "payments_total_desc")
      return Number(b.payments_total_amount || 0) - Number(a.payments_total_amount || 0);
    if (sort === "payments_count_asc")
      return Number(a.payments_count || 0) - Number(b.payments_count || 0);
    if (sort === "payments_count_desc")
      return Number(b.payments_count || 0) - Number(a.payments_count || 0);
    if (sort === "invited_users_count_asc")
      return Number(a.invited_users_count || 0) - Number(b.invited_users_count || 0);
    if (sort === "invited_users_count_desc")
      return Number(b.invited_users_count || 0) - Number(a.invited_users_count || 0);
    if (sort === "subscription_expires_at_asc")
      return compareNullableDate(a.subscription_expires_at, b.subscription_expires_at, "asc");
    if (sort === "subscription_expires_at_desc")
      return compareNullableDate(a.subscription_expires_at, b.subscription_expires_at, "desc");
    if (sort === "status_asc")
      return String(a.is_banned ? "banned" : a.panel_status || "").localeCompare(
        String(b.is_banned ? "banned" : b.panel_status || "")
      );
    if (sort === "status_desc")
      return String(b.is_banned ? "banned" : b.panel_status || "").localeCompare(
        String(a.is_banned ? "banned" : a.panel_status || "")
      );
    return stringDate(b.registration_date) - stringDate(a.registration_date);
  });

  return out;
}

export function demoUsersList(params: URLSearchParams, withExtension: boolean) {
  const extension = { id: "example:segment", label: "Demo segment" };
  const staffSelected =
    withExtension &&
    params.getAll(USERS_EXTENSION_FILTER_QUERY_PARAM).includes(`${extension.id}=staff`);
  const users = filterDemoUsers(params);
  const filtered = staffSelected ? users.filter((user) => user.user_id === 910001) : users;
  const matching = params.get("matching") === "1";
  const page = paged(filtered, params, 25);
  const items = withDemoAvatars(matching ? [] : page.items);
  return {
    ok: true,
    users: withExtension
      ? items.map((user) => ({
          ...user,
          extension_values: { [extension.id]: user.user_id === 910001 ? "Staff" : null },
        }))
      : items,
    ...(withExtension && {
      extension_columns: [extension],
      extension_filters: [{ ...extension, options: [{ value: "staff", label: "Staff" }] }],
    }),
    ...(matching && {
      matching_users: filtered.map(
        ({ user_id, minishop_id, first_name, last_name, username, email }) => ({
          user_id,
          minishop_id,
          first_name,
          last_name,
          username,
          email,
        })
      ),
    }),
    tariff_options: demoTariffOptions(),
    total: page.total,
    page: page.page,
    page_size: page.pageSize,
  };
}

export function demoSupportCounts(items: DemoTicket[] = demoSupportTickets()): DemoRecord {
  const byStatus: Record<string, number> = {
    open: 0,
    awaiting_admin: 0,
    awaiting_user: 0,
    resolved: 0,
    closed: 0,
  };
  const unread: Record<string, number> = {};
  for (const item of items) {
    const status = String(item.status);
    byStatus[status] = (byStatus[status] || 0) + 1;
    const messages = Number(item.unread_admin_count || 0);
    if (messages) unread[status] = (unread[status] || 0) + messages;
  }
  const closed = (byStatus.closed || 0) + (byStatus.resolved || 0);
  return {
    ...byStatus,
    active: items.length - closed,
    closed,
    total: items.length,
    total_unread_admin: Object.values(unread).reduce((sum, messages) => sum + messages, 0),
    unread_by_status: unread,
  };
}

export function filterDemoSupportTickets(
  items: DemoTicket[],
  params: URLSearchParams
): DemoTicket[] {
  let out = [...items];
  const status = params.get("status");
  if (status === "active")
    out = out.filter((item) => !["closed", "resolved"].includes(String(item.status)));
  else if (status === "closed")
    out = out.filter((item) => ["closed", "resolved"].includes(String(item.status)));
  else if (status) out = out.filter((item) => item.status === status);

  const priority = params.get("priority");
  if (priority) out = out.filter((item) => item.priority === priority);
  const category = params.get("category");
  if (category) out = out.filter((item) => item.category === category);
  const search = (params.get("search") || "").trim().toLowerCase();
  if (search) {
    out = out.filter((item) =>
      [item.subject, item.user?.username, item.user?.email, item.ticket_id]
        .filter(Boolean)
        .some((value) => String(value).toLowerCase().includes(search))
    );
  }

  const priorityRank: Record<string, number> = { urgent: 4, high: 3, normal: 2, low: 1 };
  const sort = params.get("sort") || "updated_desc";
  out.sort((a, b) => {
    if (sort === "importance_desc") {
      return (
        (priorityRank[String(b.priority)] || 0) - (priorityRank[String(a.priority)] || 0) ||
        stringDate(b.last_message_at || b.created_at) -
          stringDate(a.last_message_at || a.created_at)
      );
    }
    if (sort === "updated_asc") {
      return (
        stringDate(a.last_message_at || a.created_at) -
        stringDate(b.last_message_at || b.created_at)
      );
    }
    if (sort === "created_desc") return stringDate(b.created_at) - stringDate(a.created_at);
    if (sort === "created_asc") return stringDate(a.created_at) - stringDate(b.created_at);
    return (
      stringDate(b.last_message_at || b.created_at) - stringDate(a.last_message_at || a.created_at)
    );
  });
  return out;
}

export function userSnapshotForTicket(ticket: DemoTicket): DemoRecord {
  const detail = DATASET.adminUserDetails?.[String(ticket?.user_id)] || {};
  const user = detail.user || ticket?.user || {};
  const sub = detail.active_subscription || {};
  return {
    user_id: user.user_id,
    minishop_id: user.minishop_id,
    name: userName(user) || user.username || user.email || String(user.user_id || ""),
    username: user.username || "",
    email: user.email || "",
    tariff: sub.tariff_name || sub.tariff_key || "Demo",
    panel_status: user.panel_status || sub.status_from_panel || "",
    remaining: sub.end_date || "",
    regular_traffic: `${sub.traffic_used_bytes || 0} / ${sub.traffic_limit_bytes || 0}`,
    premium_traffic: `${sub.premium_used_bytes || 0} / ${sub.premium_limit_bytes || 0}`,
  };
}
