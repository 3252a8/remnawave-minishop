import type { components } from "$lib/api/openapi.generated.js";
import type { ApiClient } from "$lib/webapp/publicApi.js";
import { unwrap } from "$lib/webapp/publicApi.js";
import { cameByLink, dropArrivalLink, isArrivalToken, linkedArrivalToken } from "./arrivalLinks.js";
import { FAMILY_STORAGE_KEY } from "./session.js";
import { unitPluralBucket } from "./plurals.js";
import type { SharedAccessState, Translate } from "./types.js";

/** Sharing a subscription's devices: what the owner gives and what an invited person has. */
type Schemas = components["schemas"];
export type FamilyMember = Schemas["FamilyMemberView"];
export type FamilyPlan = Schemas["FamilyPlanView"];
export type FamilyOffer = Schemas["FamilyOfferView"];
export type FamilyExcess = Schemas["FamilyExcessView"];
export type FamilyAccess = Schemas["FamilyAccessView"];
export type FamilyInvitation = Schemas["FamilyInvitationView"];

/** The window over a screen; empty while it is closed. The people themselves are on /family. */
export type FamilyView = "" | "invite" | "link" | "member" | "close" | "leave";

/** A link survives signing in, so a new person returns to the invitation. */
function readToken(): { token: string; entryIntent: boolean } {
  if (typeof window === "undefined") return { token: "", entryIntent: false };
  const linked = linkedArrivalToken("family");
  let token = linked;
  try {
    if (linked) localStorage.setItem(FAMILY_STORAGE_KEY, linked);
    const saved = localStorage.getItem(FAMILY_STORAGE_KEY) || "";
    token = isArrivalToken(saved) ? saved : "";
  } catch {
    /* Storage may be unavailable in private browsing. */
  }
  return { token, entryIntent: cameByLink("family", token, Boolean(linked)) };
}

const initial = readToken();

export const familyState = $state({
  token: initial.token,
  entryIntent: initial.entryIntent,
  view: "" as FamilyView,
  /** Visits of the screens that show people: each one reads them again. */
  visits: 0,
  loaded: false,
  loading: false,
  loadFailed: false,
  enabled: false,
  /** The owner's subscription works. Without a plan then: the catalog does not know its tariff. */
  active: false,
  plan: null as FamilyPlan | null,
  /** A tariff with more places than now. */
  offer: null as FamilyOffer | null,
  /** What does not fit after a move to a smaller tariff. */
  excess: null as FamilyExcess | null,
  members: [] as FamilyMember[],
  access: null as FamilyAccess | null,
  /** Whose subscription this customer uses, as the profile says it. */
  shared: null as SharedAccessState | null,
  memberId: 0,
  /** The device card an invitation was started from. */
  device: null as { token: string; name: string } | null,
});

export function forgetFamilyToken(): void {
  familyState.token = "";
  familyState.entryIntent = false;
  try {
    localStorage.removeItem(FAMILY_STORAGE_KEY);
  } catch {
    /* Storage may be unavailable in private browsing. */
  }
  dropArrivalLink("family");
}

let request = 0;

/** After signing out: the invitation stays, everything about the account goes. */
export function resetFamily(): void {
  request += 1;
  Object.assign(familyState, {
    view: "",
    visits: 0,
    loaded: false,
    loading: false,
    loadFailed: false,
    enabled: false,
    active: false,
    plan: null,
    offer: null,
    excess: null,
    members: [],
    access: null,
    shared: null,
    memberId: 0,
    device: null,
  });
}

export async function loadFamily(api: ApiClient["api"]): Promise<void> {
  const current = ++request;
  familyState.loading = true;
  try {
    const data = unwrap(await api("/family"));
    if (current !== request) return;
    familyState.enabled = Boolean(data.enabled);
    familyState.active = Boolean(data.active);
    familyState.plan = (data.plan as FamilyPlan | null | undefined) ?? null;
    familyState.offer = (data.offer as FamilyOffer | null | undefined) ?? null;
    familyState.excess = (data.excess as FamilyExcess | null | undefined) ?? null;
    // A plugin or a proxy may answer for the shop with less than the contract says.
    familyState.members = data.members ?? [];
    familyState.access = (data.access as FamilyAccess | null | undefined) ?? null;
    familyState.loaded = true;
    familyState.loadFailed = false;
  } catch {
    if (current === request) familyState.loadFailed = true;
  } finally {
    if (current === request) familyState.loading = false;
  }
}

/** Something to open: a tariff with places, people already invited, or a tariff to move to. */
export function familyAvailable(state: typeof familyState = familyState): boolean {
  const { enabled, plan, offer, members } = state;
  return members.length > 0 || Boolean(enabled && plan && (plan.seats || offer));
}

export function startInvitation(device: { token: string; name: string } | null = null): void {
  familyState.device = device;
  familyState.view = "invite";
}

/** The errors of the server that have a text of their own. */
const KNOWN_ERRORS = new Set([
  "family_link_used",
  "family_link_expired",
  "family_own_link",
  "family_already_member",
  "family_own_subscription",
  "family_owner_inactive",
  "family_owner_no_room",
  "family_full",
  "family_devices_unavailable",
  "family_not_in_plan",
  "family_disabled",
  "family_name_invalid",
  "family_member_not_found",
  "family_not_member",
  "family_already_open",
  "family_already_accepted",
  "family_panel_unavailable",
  "access_denied",
]);

export function familyErrorKey(value: unknown): string {
  const code = value && typeof value === "object" && "error" in value ? String(value.error) : "";
  return `wa_${KNOWN_ERRORS.has(code) ? code : "family_failed"}`;
}

/** A device that is connected now moves to the person with the invitation: its place is free. */
export function planForDevice(
  plan: FamilyPlan,
  members: readonly FamilyMember[],
  device: unknown
): FamilyPlan {
  if (!device || !plan.occupied || plan.occupied < 2) return plan;
  const occupied = plan.occupied - 1;
  // Counted anew: `devices_left` is 0 also when more is connected than the owner has left.
  const left = plan.capacity ? plan.capacity - given(members) - occupied : plan.devices_left;
  return { ...plan, occupied, devices_left: Math.max(0, left) };
}

const given = (shares: readonly { devices: number }[]) =>
  shares.reduce((sum, share) => sum + share.devices, 0);

/** The devices screen offers to give a connected device while there is a place for a person. */
export function canGiveDevice(state: typeof familyState = familyState): boolean {
  const { enabled, plan, excess, members } = state;
  return Boolean(
    enabled &&
    plan &&
    !excess &&
    members.length < plan.seats &&
    planForDevice(plan, members, true).devices_left > 0
  );
}

/** Most devices this person can have: what is free now plus what they already hold. */
export function maxDevicesFor(plan: FamilyPlan, member: FamilyMember | null): number {
  // Without a limit there is nothing to divide: only the ceiling of a typed number is left.
  return plan.capacity ? plan.devices_left + (member?.devices ?? 0) : plan.devices_left;
}

/** Why nobody can be invited now; empty when somebody can. */
export function inviteStop(
  state: typeof familyState = familyState
): "" | "disabled" | "excess" | "places" | "answer" | "devices" | "last" {
  const { enabled, plan, excess, members } = state;
  if (!enabled || !plan) return "disabled";
  if (excess) return "excess";
  if (members.length >= plan.seats) return "places";
  if (plan.devices_left > 0) return "";
  // One device always stays with the owner, so there is nothing to disconnect either.
  if (plan.capacity - given(members) <= 1) return "last";
  // A silent panel and a full limit look the same by the number alone.
  return plan.occupied === null || plan.occupied === undefined ? "answer" : "devices";
}

/** «2 devices», and «without a device limit» for 0. */
export function familyDevices(t: Translate, language: string, count: number): string {
  if (!count) return t("wa_family_devices_unlimited");
  return t(`wa_family_devices_count_${unitPluralBucket(count, language)}`, { count });
}

/** «Connected: 2 devices» where there is no limit to compare with. */
export function connectedDevices(t: Translate, language: string, count: number): string {
  if (!count) return t("wa_family_connected_none");
  return t("wa_family_connected", { devices: familyDevices(t, language, count) });
}

/** «2 places for other people». */
export function familyPlaces(t: Translate, language: string, count: number): string {
  return t(`wa_family_places_count_${unitPluralBucket(count, language)}`, { count });
}

/** The same words at the start of a line. */
export function sentence(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export type FamilyShare = { id: number; name: string; devices: number };

/** What every person has, in the order of the invitations. */
export function familyShares(members: readonly FamilyMember[]): FamilyShare[] {
  return members.map(({ id, name, devices }) => ({ id, name, devices }));
}

export function ownDevices(plan: FamilyPlan, shares: readonly FamilyShare[]): number {
  // After a smaller plan more may be given than there is; the owner always keeps one.
  return Math.max(1, plan.capacity - given(shares));
}
