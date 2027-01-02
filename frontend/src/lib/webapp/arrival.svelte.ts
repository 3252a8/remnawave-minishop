import type { ApiClient } from "$lib/webapp/publicApi.js";
import { unwrap } from "$lib/webapp/publicApi.js";
import { dropArrivalLink, type ArrivalKind } from "./arrivalLinks.js";
import {
  familyErrorKey,
  familyState,
  forgetFamilyToken,
  type FamilyInvitation,
} from "./family.svelte.js";
import { forgetGift, giftState, type GiftPreview } from "./gifts.svelte.js";

/**
 * A person came with something for them: a gift or access to somebody's subscription. One
 * page tells what it is, to a guest over the sign-in form and to a customer before the cabinet.
 */
export type Arrival = { kind: ArrivalKind; token: string; linked: boolean };
type OpenApi = ApiClient["api"];

const LATER_KEY = "minishop.arrivalLater";
const HOUR = 3_600_000;

/** Why it cannot be taken. `dead` links never work again, `retry` is a lost connection. */
export type ArrivalProblem = { key: string; dead: boolean; retry: boolean };

export const arrivalState = $state({
  /** What is shown now; it stays after success, when its link is already forgotten. */
  current: null as Arrival | null,
  /** Opened by hand from the cabinet: shown whatever was put off. */
  asked: "" as ArrivalKind | "",
  /** How many times something was opened by hand: each time asks the shop anew. */
  openings: 0,
  later: readLater(),
  loading: false,
  loaded: false,
  busy: false,
  accepted: false,
  problem: null as ArrivalProblem | null,
  invitation: null as FamilyInvitation | null,
  gift: null as GiftPreview | null,
});

function readLater(): Record<string, number> {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(LATER_KEY) || "{}");
    if (!saved || typeof saved !== "object") return {};
    return Object.fromEntries(
      Object.entries(saved).filter(([, until]) => Number(until) > Date.now())
    ) as Record<string, number>;
  } catch {
    return {};
  }
}

function putOff(token: string, hours: number): void {
  arrivalState.later = { ...readLater(), [token]: Date.now() + hours * HOUR };
  try {
    localStorage.setItem(LATER_KEY, JSON.stringify(arrivalState.later));
  } catch {
    /* Storage may be unavailable in private browsing: then it is put off for this visit. */
  }
}

/** The link this page was opened by wins; then what was saved before, a gift first. */
export function nextArrival(): Arrival | null {
  const waiting: Arrival[] = [
    { kind: "gift" as const, token: giftState.token, linked: giftState.entryIntent },
    { kind: "family" as const, token: familyState.token, linked: familyState.entryIntent },
  ].filter(({ token }) => token);
  return (
    waiting.find(({ kind }) => kind === arrivalState.asked) ??
    waiting.find(({ linked }) => linked) ??
    waiting.find(({ token }) => !(token in arrivalState.later)) ??
    null
  );
}

/** The person came here for it: nothing else is the destination of this visit. */
export function cameForArrival(): boolean {
  return Boolean(nextArrival()?.linked);
}

/** An old saved link interrupts nobody on another screen: it waits for the home one. */
export function arrivalShown(onHome: boolean): boolean {
  const { current, asked, accepted } = arrivalState;
  return Boolean(current) && (accepted || current?.linked || asked === current?.kind || onHome);
}

/** It cannot be taken, or nothing is known of it. A failed attempt leaves the page as it was. */
export function arrivalStop(): ArrivalProblem | null {
  const { problem, invitation, gift } = arrivalState;
  return problem?.retry && (invitation || gift) ? null : problem;
}

const DEAD = new Set([
  "family_link_used",
  "family_link_expired",
  "family_own_link",
  "family_already_open",
  "gift_not_found",
  "gift_used",
  "gift_unavailable",
  // The buyer checks the link they are going to send: it is not a gift for them.
  "gift_own",
]);
const GIFT_ERRORS = new Set([
  "gift_not_found",
  "gift_unavailable",
  "gift_own",
  "gift_used",
  "gift_tariff_conflict",
  "gift_recurring_conflict",
  "gift_activation_retry",
  "gift_other_activation_pending",
]);

function problemOf(
  kind: ArrivalKind,
  value: unknown,
  otherwise = "gift_open_failed"
): ArrivalProblem {
  const code = value && typeof value === "object" && "error" in value ? String(value.error) : "";
  const key =
    kind === "family" ? familyErrorKey(value) : `wa_${GIFT_ERRORS.has(code) ? code : otherwise}`;
  return {
    key,
    dead: DEAD.has(code),
    retry: [
      "wa_family_failed",
      "wa_family_panel_unavailable",
      "wa_gift_open_failed",
      "wa_gift_activation_retry",
    ].includes(key),
  };
}

/** What stands in the way of a gift, by its state and by what the customer has now. */
function giftProblem(gift: GiftPreview): ArrivalProblem | null {
  const code =
    gift.owned && gift.status === "ready"
      ? "gift_own"
      : gift.status === "revoked"
        ? "gift_unavailable"
        : ["activated", "activating"].includes(gift.status) && !gift.claimed_by_me
          ? "gift_used"
          : gift.conflict;
  return code ? problemOf("gift", { error: code }) : null;
}

const post = (body: unknown) => ({ method: "POST" as const, body: JSON.stringify(body) });

let request = 0;

export async function loadArrival(api: OpenApi, arrival: Arrival, language: string): Promise<void> {
  const ticket = ++request;
  const same = arrivalState.current?.token === arrival.token;
  Object.assign(arrivalState, {
    current: arrival,
    loading: true,
    problem: null,
    // The same link after signing in: the page stays as it is until the new answer.
    ...(same ? {} : { loaded: false, invitation: null, gift: null }),
  });
  let problem: ArrivalProblem | null = null;
  try {
    if (arrival.kind === "gift") {
      const { gift } = unwrap(
        await api("/gifts/preview", post({ token: arrival.token, language }))
      );
      if (ticket !== request) return;
      arrivalState.gift = gift;
      arrivalState.accepted = gift.status === "activated" && gift.claimed_by_me;
      problem = giftProblem(gift);
    } else {
      const { invitation } = unwrap(
        await api("/family/invitation", post({ token: arrival.token }))
      );
      if (ticket !== request) return;
      arrivalState.invitation = invitation;
      if (invitation.conflict) problem = problemOf("family", { error: invitation.conflict });
    }
  } catch (value) {
    if (ticket !== request) return;
    problem = problemOf(arrival.kind, value);
  }
  Object.assign(arrivalState, { problem, loading: false, loaded: true });
  if (arrivalState.accepted || problem?.dead) forget(arrival.kind);
  // An old link that no longer works is nobody's news; a lost connection is tried next time.
  if (problem && (problem.dead || problem.retry) && !arrival.linked && !arrivalState.asked)
    Object.assign(arrivalState, { current: null, problem: null });
}

function forget(kind: ArrivalKind): void {
  if (kind === "gift") forgetGift();
  else forgetFamilyToken();
}

/** Takes what came. The caller reads the account again before this page is left. */
export async function acceptArrival(api: OpenApi, onaccepted: () => unknown): Promise<void> {
  const { current, busy } = arrivalState;
  if (!current || busy) return;
  arrivalState.busy = true;
  arrivalState.problem = null;
  try {
    unwrap(
      current.kind === "gift"
        ? await api("/gifts/claim", post({ token: current.token }))
        : await api("/family/accept", post({ token: current.token }))
    );
  } catch (value) {
    const problem = problemOf(current.kind, value, "gift_activation_retry");
    Object.assign(arrivalState, { problem, busy: false });
    if (problem.dead) forget(current.kind);
    return;
  }
  // `current` stays: the page tells that it is done until the person leaves it.
  arrivalState.accepted = true;
  forget(current.kind);
  if (current.kind === "gift") giftState.revision += 1;
  try {
    await onaccepted();
  } catch {
    // It is done; only the fresh numbers did not come. They come with the next visit.
  }
  arrivalState.busy = false;
}

/** Leaves the page. What was not taken comes back tomorrow, or next week if it cannot be taken. */
export function leaveArrival(): void {
  const { current, accepted, problem } = arrivalState;
  if (current && !accepted && !problem?.dead) putOff(current.token, problem ? 24 * 7 : 24);
  if (current) dropArrivalLink(current.kind);
  if (current?.kind === "gift") giftState.entryIntent = false;
  if (current?.kind === "family") familyState.entryIntent = false;
  Object.assign(arrivalState, {
    current: null,
    asked: "",
    accepted: false,
    loaded: false,
    problem: null,
    invitation: null,
    gift: null,
  });
}

/** Opens what was put off: the cabinet keeps a line for it. */
export function openArrival(kind: ArrivalKind): void {
  arrivalState.asked = kind;
  arrivalState.openings += 1;
}
