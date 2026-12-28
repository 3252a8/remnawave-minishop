/**
 * What the views of «Settings» say of the customer (webapp/settings): the ways to sign in,
 * where the notifications go, the plan. All of it is in the data the cabinet has already;
 * the views ask the server for nothing.
 */
import { orderAuthProviders } from "$lib/webapp/authHelpers.js";
import type { NotificationPreferences } from "$lib/webapp/notificationPreferences.js";
import { unitPluralBucket } from "$lib/webapp/plurals.js";
import { isForeverSubscription } from "$lib/webapp/traffic.js";
import { isTrialSubscription } from "$lib/webapp/tariffs.js";
import type { SubscriptionView, Translate, UserProfile } from "$lib/webapp/types.js";

/** A way to sign in the shop offers, linked to the account or not yet. */
export type LoginWay = { id: string; linked: boolean };

type Identity = { provider?: string };

/**
 * The ways to sign in the shop offers now, in the core's order. A linked account of a
 * service the shop has switched off opens nothing, so it is no way in.
 */
export function loginWays(
  user: UserProfile,
  providers: readonly string[],
  emailAuthEnabled: boolean
): LoginWay[] {
  const identities = new Set(
    ((user.external_identities || []) as Identity[]).map(({ provider }) => String(provider || ""))
  );
  const linked: Record<string, boolean> = {
    telegram: Boolean(user.telegram_linked),
    email: Boolean(user.email),
    passkey: Boolean((user.passkeys as unknown[] | undefined)?.length),
  };
  const offered = providers.filter((id) => id !== "qr" && id !== "email");
  // Telegram opens the Mini App whatever the sign-in page offers.
  if (user.telegram_linked) offered.push("telegram");
  if (emailAuthEnabled && (providers.includes("email") || user.email)) offered.push("email");
  return orderAuthProviders(offered).map((id) => ({
    id,
    linked: linked[id] ?? identities.has(id),
  }));
}

/** What to say under the ways: what is safe already, or what to link next. */
export type LoginAdvice =
  { id: "safe"; way: string } | { id: "email" | "telegram" | "another" } | null;

/**
 * With Telegram and another way in the customer hears which one stays when Telegram is out
 * of reach; with one way only, what to link: the email first, as far as the shop offers it.
 */
export function loginAdvice(ways: readonly LoginWay[]): LoginAdvice {
  const linked = ways.filter((way) => way.linked).map((way) => way.id);
  const free = ways.filter((way) => !way.linked).map((way) => way.id);
  if (linked.length > 1) {
    const other = linked.find((id) => id !== "telegram");
    return linked.includes("telegram") && other ? { id: "safe", way: other } : null;
  }
  if (!free.length) return null;
  if (free.includes("email")) return { id: "email" };
  return { id: free.includes("telegram") ? "telegram" : "another" };
}

/** The name of a way inside a phrase: «email», «passkey», «Google». */
export function wayWord(id: string, name: string, t: Translate): string {
  if (id === "email") return t("wa_settings_way_email");
  if (id === "passkey") return t("wa_settings_way_passkey");
  return name;
}

export function waysCount(count: number, t: Translate, language: string): string {
  return t(`wa_settings_ways_${unitPluralBucket(count, language)}`, { count });
}

export type ChannelId = "telegram" | "email";

/** The channels a notification may come by: an address to write to is there. */
export function notificationChannels(user: UserProfile, emailAuthEnabled: boolean): ChannelId[] {
  const out: ChannelId[] = [];
  if (user.telegram_linked) out.push("telegram");
  if (emailAuthEnabled && (user.notification_email || user.email)) out.push("email");
  return out;
}

export type NotificationKind = "system" | "marketing";

export const notificationKey = (
  kind: NotificationKind,
  channel: ChannelId
): keyof NotificationPreferences => `${kind}_${channel}`;

/** The channels notifications of `kind` are on for. */
export function enabledChannels(
  preferences: NotificationPreferences,
  channels: readonly ChannelId[],
  kind: NotificationKind
): ChannelId[] {
  return channels.filter((channel) => preferences[notificationKey(kind, channel)]);
}

export type PlanFact = {
  /** `active` — the server sends no end. */
  state: "none" | "active" | "forever" | "until";
  trial: boolean;
  /** «15 May» and «2037»; empty without an end. */
  day: string;
  year: string;
  /** Both as the language writes them: «May 15, 2037». */
  date: string;
  /** The renewal by itself: on, off while it could be on, or nothing to say. */
  renews: "on" | "off" | "";
};

/** The day of the end as the server writes it: dd.mm.yyyy first, else the date itself. */
function endDay(subscription: SubscriptionView): Date | null {
  const text = /(\d{2})\.(\d{2})\.(\d{4})/.exec(String(subscription.end_date_text || ""));
  if (text) return new Date(Date.UTC(+text[3], +text[2] - 1, +text[1]));
  const iso = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(subscription.end_date || ""));
  return iso ? new Date(Date.UTC(+iso[1], +iso[2] - 1, +iso[3])) : null;
}

function written(date: Date, language: string, year?: "numeric"): string {
  // Russian ends the date with an abbreviated «year» (U+0433), which the cards do without.
  return new Intl.DateTimeFormat(language, { day: "numeric", month: "long", year, timeZone: "UTC" })
    .format(date)
    .replace(/\s*\u0433\.$/, "")
    .replace(/\s/g, "\u00a0");
}

export function planFact(subscription: SubscriptionView, language: string): PlanFact {
  const nothing = { trial: false, day: "", year: "", date: "", renews: "" } as const;
  if (!subscription?.active) return { ...nothing, state: "none" };
  const end = endDay(subscription);
  if (isForeverSubscription(subscription) || (end && end.getUTCFullYear() >= 2099))
    return { ...nothing, state: "forever" };
  if (!end) return { ...nothing, state: "active" };
  const trial = isTrialSubscription(subscription);
  return {
    state: "until",
    trial,
    day: written(end, language),
    year: String(end.getUTCFullYear()),
    date: written(end, language, "numeric"),
    renews: subscription.auto_renew_enabled
      ? "on"
      : subscription.auto_renew_available && !trial
        ? "off"
        : "",
  };
}
