import { decodeInvitationPayload } from "./inviteLinks.js";

/** The links that bring a person here with something for them: a gift or shared access. */
export type ArrivalKind = "gift" | "family";

const TOKEN = /^[A-Za-z0-9_-]{43}$/;
const START_KEYS = ["ref", "start", "start_param", "startapp", "tgWebAppStartParam"] as const;
/** A damaged link is asked for all the same: the shop answers that there is no such link. */
const UNKNOWN_TOKEN = "X".repeat(43);

export function isArrivalToken(value: unknown): value is string {
  return typeof value === "string" && TOKEN.test(value);
}

/** Start parameters of the address and of Telegram: a letter and a Mini App link carry them. */
function startValues(launched?: string | null): string[] {
  const query = new URLSearchParams(window.location.search);
  const launch = new URLSearchParams(String(window.location.hash || "").slice(1));
  const telegram = (
    window as { Telegram?: { WebApp?: { initDataUnsafe?: { start_param?: string | null } } } }
  ).Telegram;
  return [
    launched,
    telegram?.WebApp?.initDataUnsafe?.start_param,
    new URLSearchParams(launch.get("tgWebAppData") || "").get("start_param"),
    launch.get("tgWebAppStartParam"),
    ...START_KEYS.map((key) => query.get(key)),
  ].filter((value): value is string => Boolean(value));
}

const direct = (kind: ArrivalKind) => new URLSearchParams(window.location.search).get(kind) ?? "";

/** The secret of a link that is whole; `launched` is the start parameter Telegram gave. */
export function wholeArrivalToken(kind: ArrivalKind, launched?: string | null): string {
  const started = startValues(launched).map((value) =>
    value.startsWith(`${kind}_`) ? value.slice(kind.length + 1) : ""
  );
  // A shop may have a code of its own that begins with the same word.
  return [direct(kind), ...started].find(isArrivalToken) ?? "";
}

/** A shop may have chosen the same word for its invitations to register: those are not ours. */
function isInvitation(kind: ArrivalKind, value: string): boolean {
  const payload = `${kind}_${value}`;
  return decodeInvitationPayload(payload) !== payload;
}

/** The secret in the link this page was opened by; empty when it was not such a link. */
export function linkedArrivalToken(kind: ArrivalKind): string {
  if (typeof window === "undefined") return "";
  const value = direct(kind);
  return wholeArrivalToken(kind) || (value && !isInvitation(kind, value) ? UNKNOWN_TOKEN : "");
}

const visitKey = (kind: ArrivalKind) => `minishop.arrivalVisit.${kind}`;

/**
 * Whether this visit began with the link of `token`. Signing in through another site comes back
 * to an address without the link, so the tab remembers it until the person has answered.
 */
export function cameByLink(kind: ArrivalKind, token: string, linked: boolean): boolean {
  try {
    if (linked) window.sessionStorage.setItem(visitKey(kind), token);
    return linked || (Boolean(token) && window.sessionStorage.getItem(visitKey(kind)) === token);
  } catch {
    return linked;
  }
}

/** After the person has answered, neither a reload nor the next screen brings the link again. */
export function dropArrivalLink(kind: ArrivalKind): void {
  try {
    window.sessionStorage.removeItem(visitKey(kind));
  } catch {
    /* Storage may be unavailable in private browsing. */
  }
  const url = new URL(window.location.href);
  const before = url.search;
  if (!isInvitation(kind, direct(kind))) url.searchParams.delete(kind);
  for (const key of START_KEYS)
    if (isArrivalToken(url.searchParams.get(key)?.replace(`${kind}_`, "")))
      url.searchParams.delete(key);
  if (url.search !== before) window.history.replaceState(window.history.state, "", url);
}
