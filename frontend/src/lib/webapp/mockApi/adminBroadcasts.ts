import { attachDemoSurvey, demoSurveyTitle } from "./surveys";
import { DEV_MOCK } from "../previewMock";
import { demoTariffOptions } from "./subscriptionPlans";
import { jsonBody } from "../demoMockRuntime.js";
import { broadcastClients, deviceClientLabel } from "../deviceClient";
import { demoAvatarUrl } from "../demoAvatars.js";
import {
  DATASET,
  type CloneFn,
  type DemoRecord,
  type DemoUserDetail,
  type DemoAdminUser,
} from "./dataset";
import { demoRegisteredDevices, filterDemoUsers, withDemoAdminUserMetrics } from "./users";
import { demoBroadcastFailures } from "./broadcastFailures";
import { demoBroadcasts, setDemoBroadcasts } from "./state";
import { issueReviewEnabled } from "./issueReview";
import { SHORTCODE_TOKEN_RE } from "$lib/richtext/telegramHtml";

const DEMO_SHORTCODE_META: [string, string, string][] = [
  ["first_name", "db", "First name"],
  ["last_name", "db", "Last name"],
  ["username", "db", "@username"],
  ["user_id", "db", "User ID"],
  ["email", "db", "User email"],
  ["end_date", "db", "Subscription end date"],
  ["days_left", "db", "Days until expiry"],
  ["subscription_status", "db", "Subscription status"],
  ["tariff_name", "db", "Tariff name"],
  ["tariff_price", "db", "Tariff price"],
  ["traffic_used", "db", "Traffic used, GB"],
  ["traffic_limit", "db", "Traffic limit, GB"],
  ["traffic_left", "db", "Traffic left, GB"],
  ["install_link", "db", "Connection guide link"],
  ["miniapp_link", "db", "Mini App link"],
  ["gifts_link", "db", "My gifts"],
  ["gift_checkout_link", "db", "Gift checkout"],
  ["config_link", "panel", "Subscription key link"],
  ["referral_code", "db", "Referral code"],
  ["referral_bot_link", "db", "Referral link (bot)"],
  ["referral_webapp_link", "db", "Referral link (Mini App)"],
];

const DEMO_SHORTCODE_VALUES: Record<string, string> = {
  first_name: "Alex",
  last_name: "Petrov",
  username: "@alex",
  user_id: "100245",
  email: "alex@example.com",
  end_date: "2030-05-01",
  days_left: "42",
  subscription_status: "active",
  tariff_name: "Premium",
  tariff_price: "299 RUB",
  traffic_used: "30",
  traffic_limit: "100",
  traffic_left: "70",
  install_link: "https://app.example/s/demo",
  miniapp_link: "https://app.example/",
  gifts_link: "https://app.example/invite/gifts",
  gift_checkout_link: "https://app.example/invite/gifts/new",
  config_link: "happ://crypt4/demo",
  referral_code: "AB12CD",
  referral_bot_link: "https://t.me/demo_bot?start=ref_uAB12CD",
  referral_webapp_link: "https://app.example/?ref=uAB12CD",
  "sample-tools.plan_label": "Additional services",
};

function demoBroadcastShortcodes(): { shortcodes: DemoRecord[]; allowed_tags: string[] } {
  return {
    shortcodes: [
      ...DEMO_SHORTCODE_META.map(([name, cost, description]) => ({
        name,
        cost,
        description,
      })),
      ...(issueReviewEnabled()
        ? [
            {
              name: "sample-tools.plan_label",
              cost: "db",
              description: "Additional services plan",
              owner: "sample-tools",
            },
          ]
        : []),
    ],
    allowed_tags: ["b", "i", "u", "s", "code", "a", "pre", "blockquote"],
  };
}

function renderDemoShortcodes(text: string): { text: string; unknown: string[] } {
  const unknown = new Set<string>();
  const rendered = text.replace(SHORTCODE_TOKEN_RE, (whole, name: string) => {
    if (name in DEMO_SHORTCODE_VALUES) return DEMO_SHORTCODE_VALUES[name];
    unknown.add(name);
    return whole;
  });
  return { text: rendered, unknown: [...unknown] };
}

type AdminBroadcastRequest = {
  cleanPath: string;
  method: string;
  options: RequestInit;
  params: URLSearchParams;
  clone: CloneFn;
};

const clientTargets = new Set<string>();

function demoVersion(value: string): number[] | null {
  const match = /^v?(\d+(?:\.\d+){0,5})(?:[-.]?(alpha|beta|rc)[.-]?(\d*))?(?:\+[\w.-]+)?$/i.exec(
    value
  );
  if (!match) return null;
  const parts = match[1].split(".").map(Number);
  while (parts.length < 6) parts.push(0);
  return [...parts, ["alpha", "beta", "rc", ""].indexOf(match[2] || ""), Number(match[3] || 0)];
}

function clientLabel(target: string): string {
  const [, key, , version, , os] = target.split(":");
  return (
    (broadcastClients.find((c) => c.key === key)?.name || key) +
    " < " +
    version +
    (os ? " · " + os : "")
  );
}

export function demoUserPlatforms(detail: DemoUserDetail): Map<string, string> {
  const platforms = new Map<string, string>();
  if (!detail.user?.is_banned) {
    for (const device of demoRegisteredDevices(detail)) {
      const name = String(device.platform || device.platform_label || "").split(" ")[0];
      if (name) platforms.set(`platform:${name.toLowerCase()}`, name);
      const label = deviceClientLabel(device.user_agent ?? device.userAgent);
      for (const target of clientTargets) {
        const [, key, , threshold, , os] = target.split(":");
        const app = broadcastClients.find((c) => c.key === key);
        if (!app || (os && name.toLowerCase() !== os) || !label.startsWith(app.name + " "))
          continue;
        const current = demoVersion(label.slice(app.name.length + 1)),
          max = demoVersion(threshold);
        if (!current || !max) continue;
        const different = current.findIndex((n, i) => n !== max[i]);
        if (different >= 0 && current[different] < max[different])
          platforms.set(target, clientLabel(target));
      }
    }
  }
  return platforms;
}

function demoPlatformGroups() {
  const groups = new Map<string, { name: string; users: Set<string>; emails: Set<string> }>();
  for (const target of clientTargets)
    groups.set(target, { name: clientLabel(target), users: new Set(), emails: new Set() });
  for (const [id, detail] of Object.entries(DATASET.adminUserDetails || {})) {
    const excluded = detail.broadcast_audience_exclusions;
    for (const [target, name] of demoUserPlatforms(detail)) {
      const group = groups.get(target) || {
        name,
        users: new Set<string>(),
        emails: new Set<string>(),
      };
      groups.set(target, group);
      if (Array.isArray(excluded) && excluded.includes(target)) continue;
      group.users.add(id);
      if (detail.user?.email) group.emails.add(id);
    }
  }
  return groups;
}

type DemoAudienceFilters = Record<string, string | string[]>;
const namedAudiences = new Map<
  string,
  { target: string; name: string; filters: DemoAudienceFilters }
>();

function filteredMembers(filters: DemoAudienceFilters) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (Array.isArray(value)) value.forEach((entry) => params.append("extension_filter", entry));
    else if (value) params.set(key, value);
  }
  if (!["app", "platform", "device", "client"].some((key) => filters[key]))
    return filterDemoUsers(params);
  return filterDemoUsers(params).filter((user) => matchedDemoDevices(user, filters).length > 0);
}

function matchedDemoDevices(
  user: DemoAdminUser,
  filters: DemoAudienceFilters,
  exactPlatform = false
) {
  const detail = DATASET.adminUserDetails?.[String(user.user_id)];
  if (!detail) return [];
  const name = broadcastClients.find((app) => app.key === filters.app)?.name;
  if (filters.app && !name) return [];
  const threshold = demoVersion(String(filters.version || ""));
  return demoRegisteredDevices(detail).filter((device) => {
    const label = deviceClientLabel(device.user_agent ?? device.userAgent);
    if (
      exactPlatform &&
      filters.platform &&
      String(device.platform || device.platform_label || "")
        .split(" ")[0]
        .toLowerCase() !== String(filters.platform).toLowerCase()
    )
      return false;
    if (
      filters.platform &&
      !String(device.platform || device.platform_label || "")
        .toLowerCase()
        .includes(String(filters.platform).toLowerCase())
    )
      return false;
    if (
      filters.device &&
      !String(device.device_model || device.deviceModel || "")
        .toLowerCase()
        .includes(String(filters.device).toLowerCase())
    )
      return false;
    if (
      filters.client &&
      !String(device.user_agent ?? device.userAgent ?? "")
        .toLowerCase()
        .includes(String(filters.client).toLowerCase())
    )
      return false;
    if (!name) return true;
    if (label !== name && !label.startsWith(name + " ")) return false;
    if (!threshold) return !filters.version;
    const actual = demoVersion(label.slice(name.length + 1));
    if (!actual) return false;
    const first = actual.findIndex((n, i) => n !== threshold[i]);
    const difference = first < 0 ? 0 : actual[first] - threshold[first];
    return filters.comparison === "eq"
      ? difference === 0
      : filters.comparison === "gte"
        ? difference >= 0
        : difference < 0;
  });
}

function targetMembers(target: string) {
  const saved = namedAudiences.get(target);
  if (saved) return filteredMembers(saved.filters);
  if (target.startsWith("client:") || target.startsWith("platform:")) {
    const ids = demoPlatformGroups().get(target)?.users;
    return filterDemoUsers(new URLSearchParams()).filter((u) => ids?.has(String(u.user_id)));
  }
  const filters: Record<string, string> = {
    all: "active",
    active: "active_subscription",
    inactive: "inactive_subscription",
    expired: "expired_subscription",
  };
  if (target.startsWith("tariff:")) return filteredMembers({ tariff_filter: target });
  if (target === "admins") return filteredMembers({}).filter((u) => u.is_admin);
  if (target === "never") return filteredMembers({ tariff_filter: "no_subscription" });
  if (!filters[target]) return [];
  return filteredMembers({ filter: filters[target] });
}

/** The backend fallback: full name, then @username, then email, then the Minishop id. */
function memberName(u: DemoAdminUser): string {
  const full = [u.first_name, u.last_name].filter(Boolean).join(" ").trim();
  return full || (u.username ? `@${u.username}` : u.email || String(u.minishop_id || u.user_id));
}

const MEMBER_STATUS_ORDER = ["active", "limited", "expired", "disabled", "bot_only", "banned"];

/** Mirrors the server: the whole audience is ordered, empty values go last. */
function sortDemoMembers(rows: DemoAdminUser[], sort: string): void {
  const match = /^(user|status|expires|registered|payments)_(asc|desc)$/.exec(sort);
  if (!match) return;
  const [, field, direction] = match;
  const key = (raw: DemoAdminUser): string | number | null => {
    const u = withDemoAdminUserMetrics(raw);
    if (field === "user") return memberName(u).replace(/^@/, "").toLocaleLowerCase();
    if (field === "registered") return u.registration_date || null;
    if (field === "expires") return u.subscription_expires_at || null;
    if (field === "payments") return Number(u.payments_count || 0);
    const status = u.is_banned ? "banned" : String(u.panel_status || "bot_only");
    const rank = MEMBER_STATUS_ORDER.indexOf(status);
    return rank < 0 ? MEMBER_STATUS_ORDER.length : rank;
  };
  const keys = new Map(rows.map((row) => [row, key(row)]));
  const factor = direction === "desc" ? -1 : 1;
  rows.sort((a, b) => {
    const left = keys.get(a) ?? null;
    const right = keys.get(b) ?? null;
    if (left === null || right === null) return left === right ? 0 : left === null ? 1 : -1;
    return (left < right ? -1 : left > right ? 1 : 0) * factor;
  });
}

export function adminBroadcastDemoResponse({
  cleanPath,
  method,
  options,
  params,
  clone,
}: AdminBroadcastRequest): unknown | undefined {
  if (cleanPath === "/admin/audiences") {
    if (method === "GET")
      return {
        ok: true,
        saved: [...namedAudiences.values()],
        tariffs: Object.fromEntries(
          demoTariffOptions().map((t) => [
            t.tariff_key,
            t.tariff_names?.[DEV_MOCK.config.language] || t.tariff_names?.en || t.tariff_key,
          ])
        ),
        extension_filters: [],
      };
    const body = jsonBody(options),
      target = "saved:" + String(body.id).replaceAll("-", "");
    if (body.action === "remove") namedAudiences.delete(target);
    else
      namedAudiences.set(target, {
        target,
        name: String(body.name),
        filters: (body.filters || {}) as DemoAudienceFilters,
      });
    return { ok: true, target };
  }
  if (cleanPath === "/admin/audiences/members" && method === "POST") {
    const b = jsonBody(options),
      target = String(b.target || "")
        .trim()
        .toLowerCase(),
      rows = target
        ? targetMembers(target)
        : filteredMembers((b.filters || {}) as DemoAudienceFilters);
    const start = Number(b.page || 0) * Number(b.page_size || 25);
    sortDemoMembers(rows, String(b.sort || ""));
    const [kind, ref, , version, , platform] = target.split(":");
    const filters: DemoAudienceFilters =
      namedAudiences.get(target)?.filters ??
      (b.filters as DemoAudienceFilters | undefined) ??
      (kind === "platform"
        ? { platform: ref }
        : kind === "client"
          ? { app: ref, version, comparison: "lt", platform: platform || "" }
          : {});
    return {
      ok: true,
      total: rows.length,
      users: rows.slice(start, start + Number(b.page_size || 25)).map((raw) => {
        const u = withDemoAdminUserMetrics(raw);
        // The same photo the demo users table shows for this user.
        const avatar = demoAvatarUrl(u) || null;
        const devices = ["app", "platform", "device", "client"].some((k) => filters[k])
          ? matchedDemoDevices(u, filters, kind === "client" || kind === "platform").slice(0, 3)
          : [];
        return {
          user_id: u.user_id,
          minishop_id: u.minishop_id,
          name: memberName(u),
          first_name: u.first_name ?? null,
          last_name: u.last_name ?? null,
          username: u.username,
          avatar_url: avatar,
          telegram_photo_url: avatar,
          email: u.email ?? null,
          status: u.panel_status || "bot_only",
          is_banned: Boolean(u.is_banned),
          tariff_key: u.subscription_plan?.tariff_key ?? u.subscription_plan_key ?? null,
          is_trial: u.subscription_plan?.kind === "trial",
          registered_at: u.registration_date ?? null,
          expires_at: u.subscription_expires_at ?? null,
          payments_count: u.payments_count || 0,
          has_telegram: Boolean(u.telegram_id),
          has_email: Boolean(u.email),
          has_referrer: Boolean(u.referred_by_id),
          premium_state:
            filters.premium_traffic && filters.premium_traffic !== "all"
              ? (u.premium_traffic?.state ?? "none")
              : null,
          devices: devices.map((d) => ({
            platform: String(d.platform || d.platform_label || ""),
            model: String(d.deviceModel || d.device_model || ""),
            client: String(d.userAgent || d.user_agent || ""),
          })),
        };
      }),
    };
  }
  if (cleanPath === "/admin/broadcast/client-audiences" && method === "POST") {
    const body = jsonBody(options),
      target = String(body.target || "");
    const [, key, , threshold] = target.split(":");
    if (!broadcastClients.some((c) => c.key === key) || !demoVersion(threshold))
      return { ok: false };
    if (body.action === "remove") clientTargets.delete(target);
    else clientTargets.add(target);
    return { ok: true, target };
  }
  if (cleanPath === "/admin/broadcast/audience-counts") {
    const platforms = params.get("scope") === "local" ? [] : [...demoPlatformGroups()];
    return {
      ok: true,
      counts: {
        all: 1280,
        active: 742,
        inactive: 538,
        expired: 311,
        never: 227,
        admins: 2,
        ...Object.fromEntries(platforms.map(([target, group]) => [target, group.users.size])),
      },
      audiences: [
        ...[...namedAudiences.values()].map((x) => ({
          target: x.target,
          label_key: x.target,
          fallback_label: x.name,
          group_label_key: "audience_saved",
          group_fallback_label: "Saved audiences",
          order: 500,
        })),
        ...platforms.map(([target, group]) => ({
          target,
          label_key: `broadcast_target_platform_${target.slice("platform:".length)}`,
          fallback_label: group.name,
          order: 600,
          group_label_key: target.startsWith("client:")
            ? "broadcast_audience_group_versions"
            : "broadcast_audience_group_platforms",
          group_fallback_label: "Registered device platform",
        })),
      ],
      email_enabled: true,
    };
  }
  if (cleanPath === "/admin/broadcast" && method === "POST") {
    const body = jsonBody(options);
    const channels = Array.isArray(body.channels) ? body.channels : ["telegram"];
    const targets = Array.isArray(body.targets)
      ? body.targets.map(String)
      : [String(body.target || "all")];
    const target = targets[0] || "all";
    let recipientCount = target === "admins" ? 2 : 1280;
    let emailCount = target === "admins" ? 1 : 486;
    if (targets.some((item) => item.startsWith("saved:"))) {
      const members = new Map(
        targets.flatMap((t) => targetMembers(t).map((u) => [u.user_id, u] as const))
      );
      recipientCount = members.size;
      emailCount = [...members.values()].filter((u) => u.email).length;
    }
    if (targets.length && targets.every((item) => item.startsWith("platform:"))) {
      const platforms = demoPlatformGroups();
      recipientCount = new Set(targets.flatMap((item) => [...(platforms.get(item)?.users || [])]))
        .size;
      emailCount = new Set(targets.flatMap((item) => [...(platforms.get(item)?.emails || [])]))
        .size;
    }
    const queued = channels.includes("telegram") ? recipientCount : 0;
    const emailQueued = channels.includes("email") ? emailCount : 0;
    const scheduledAt = body.scheduled_at ? new Date(String(body.scheduled_at)) : new Date();
    const scheduled = scheduledAt.getTime() > Date.now();
    if (body.survey_id && !body.save_as_draft) {
      const currentId = String(DATASET.currentUser?.user_id);
      const included =
        targets.includes("all") ||
        targets.includes(`user:${currentId}`) ||
        targets.some((t) => targetMembers(t).some((u) => String(u.user_id) === currentId));
      attachDemoSurvey(
        Number(body.survey_id),
        !scheduled && included,
        scheduled ? 0 : recipientCount
      );
    }
    const existing = demoBroadcasts();
    const broadcastId =
      Math.max(100, ...existing.map((item) => Number(item.broadcast_id) || 0)) + 1;
    const now = new Date().toISOString();
    const broadcast: DemoRecord = {
      broadcast_id: body.save_as_draft && body.draft_id ? body.draft_id : broadcastId,
      survey_id: body.survey_id,
      exclude_blocked_telegram: body.exclude_blocked_telegram,
      status: body.save_as_draft
        ? body.scheduled_at
          ? "draft_scheduled"
          : "draft"
        : scheduled
          ? "scheduled"
          : "running",
      target,
      targets,
      channels,
      texts:
        body.texts && typeof body.texts === "object" && Object.keys(body.texts).length
          ? body.texts
          : { ru: String(body.text || "") },
      email_subjects:
        body.email_subjects && typeof body.email_subjects === "object"
          ? body.email_subjects
          : body.email_subject
            ? { ru: String(body.email_subject) }
            : {},
      buttons: Array.isArray(body.buttons) ? body.buttons : [],
      scheduled_at: scheduledAt.toISOString(),
      created_at: now,
      started_at: scheduled ? null : now,
      finished_at: null,
      updated_at: now,
      recipient_count: scheduled ? 0 : recipientCount,
      total_deliveries: scheduled ? 0 : queued + emailQueued,
      successful_deliveries: 0,
      failed_deliveries: 0,
      telegram_sent: 0,
      telegram_failed: 0,
      email_sent: 0,
      email_failed: 0,
      last_error: null,
    };
    if (body.save_as_draft || !target.startsWith("user:"))
      setDemoBroadcasts([
        broadcast,
        ...existing.filter((item) => item.broadcast_id !== body.draft_id),
      ]);
    return {
      ok: true,
      queued,
      failed: 0,
      email_queued: emailQueued,
      target,
      channels,
      broadcast,
    };
  }
  if (cleanPath === "/admin/broadcasts" && method === "GET") {
    const next = demoBroadcasts().map((item) => {
      if (item.status !== "running") return item;
      const total = Number(item.total_deliveries || 0);
      const sent = Math.min(total, Number(item.successful_deliveries || 0) + 117);
      const telegramSent =
        Array.isArray(item.channels) && item.channels.includes("telegram")
          ? Math.min(total, Number(item.telegram_sent || 0) + 91)
          : 0;
      const emailSent = Math.max(0, sent - telegramSent - Number(item.failed_deliveries || 0));
      const completed = total > 0 && sent + Number(item.failed_deliveries || 0) >= total;
      return {
        ...item,
        status: completed ? "completed_with_errors" : "running",
        successful_deliveries: sent,
        telegram_sent: telegramSent,
        email_sent: emailSent,
        updated_at: new Date().toISOString(),
        finished_at: completed ? new Date().toISOString() : null,
      };
    });
    setDemoBroadcasts(next);
    const draft = (item: DemoRecord) => String(item.status).startsWith("draft");
    return {
      ok: true,
      broadcasts: clone(next.filter((item) => !draft(item))),
      drafts: clone(next.filter(draft)),
    };
  }
  const broadcastFailuresMatch = cleanPath.match(/^\/admin\/broadcasts\/(\d+)\/failures$/);
  if (broadcastFailuresMatch && method === "GET") {
    return demoBroadcastFailures(Number(broadcastFailuresMatch[1]), params);
  }
  const broadcastItemMatch = cleanPath.match(/^\/admin\/broadcasts\/(\d+)$/);
  if (broadcastItemMatch && method === "DELETE") {
    const broadcastId = Number(broadcastItemMatch[1]);
    setDemoBroadcasts(demoBroadcasts().filter((item) => Number(item.broadcast_id) !== broadcastId));
    return { ok: true, deleted: true, broadcast_id: broadcastId };
  }
  if (broadcastItemMatch && method === "PATCH") {
    const broadcastId = Number(broadcastItemMatch[1]);
    const body = jsonBody(options);
    const scheduledAt = new Date(String(body.scheduled_at || ""));
    const next = demoBroadcasts().map((item) =>
      Number(item.broadcast_id) === broadcastId
        ? {
            ...item,
            status: "scheduled",
            scheduled_at: scheduledAt.toISOString(),
            updated_at: new Date().toISOString(),
          }
        : item
    );
    setDemoBroadcasts(next);
    return {
      ok: true,
      ...clone(next.find((item) => Number(item.broadcast_id) === broadcastId) || {}),
    };
  }
  if (cleanPath === "/admin/broadcast/shortcodes") {
    return { ok: true, ...demoBroadcastShortcodes() };
  }
  if (cleanPath === "/admin/broadcast/preview" && method === "POST") {
    const body = jsonBody(options);
    const title = body.survey_id ? demoSurveyTitle(Number(body.survey_id)) : "";
    const rendered = renderDemoShortcodes([body.text, title].filter(Boolean).join("\n\n"));
    const subjectRaw = String(body.email_subject || "");
    return {
      ok: true,
      rendered_text: rendered.text,
      rendered_subject: subjectRaw ? renderDemoShortcodes(subjectRaw).text : null,
      unknown_shortcodes: rendered.unknown,
      length: rendered.text.length,
      sent: String(body.mode || "render") === "send_telegram",
    };
  }
  return undefined;
}
