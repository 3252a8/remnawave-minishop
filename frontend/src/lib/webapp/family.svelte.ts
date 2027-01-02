import type { components } from "$lib/api/openapi.generated.js";
import type { ApiClient } from "$lib/webapp/publicApi.js";
import { unwrap } from "$lib/webapp/publicApi.js";
import { FAMILY_STORAGE_KEY } from "./session.js";
import { unitPluralBucket } from "./plurals.js";
import type { SharedAccessState, Translate } from "./types.js";

/** Sharing a subscription's devices: what the owner gives and what an invited person has. */
type Schemas = components["schemas"];
export type FamilyMember = Schemas["FamilyMemberView"];
export type FamilyPlan = Schemas["FamilyPlanView"];
export type FamilyAccess = Schemas["FamilyAccessView"];
export type FamilyInvitation = Schemas["FamilyInvitationView"];

/** The window of this feature; empty while it is closed. */
export type FamilyView =
  "" | "list" | "invite" | "link" | "member" | "close" | "choose" | "access" | "leave" | "incoming";

const TOKEN = /^[A-Za-z0-9_-]{43}$/;

/** A link survives signing in, so a new person returns to the invitation. */
function readToken(): { token: string; entryIntent: boolean } {
  if (typeof window === "undefined") return { token: "", entryIntent: false };
  const fromLink = new URLSearchParams(window.location.search).get("family") || "";
  const entryIntent = TOKEN.test(fromLink);
  try {
    if (entryIntent) localStorage.setItem(FAMILY_STORAGE_KEY, fromLink);
    const saved = localStorage.getItem(FAMILY_STORAGE_KEY) || "";
    return { token: TOKEN.test(saved) ? saved : "", entryIntent };
  } catch {
    return { token: entryIntent ? fromLink : "", entryIntent };
  }
}

const initial = readToken();

export const familyState = $state({
  token: initial.token,
  entryIntent: initial.entryIntent,
  view: "" as FamilyView,
  /** Visits of the devices screen: each one reads the people again. */
  visits: 0,
  loaded: false,
  loading: false,
  loadFailed: false,
  enabled: false,
  plan: null as FamilyPlan | null,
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
  const url = new URL(window.location.href);
  if (!url.searchParams.has("family")) return;
  url.searchParams.delete("family");
  window.history.replaceState(window.history.state, "", url);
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
    plan: null,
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
    familyState.plan = (data.plan as FamilyPlan | null | undefined) ?? null;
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

/** Something to open: a tariff with places, people already invited, or a bigger tariff. */
export function familyAvailable(state: typeof familyState = familyState): boolean {
  return state.members.length > 0 || (state.enabled && state.plan !== null);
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
]);

export function familyErrorKey(value: unknown): string {
  const code = value && typeof value === "object" && "error" in value ? String(value.error) : "";
  return `wa_${KNOWN_ERRORS.has(code) ? code : "family_failed"}`;
}

/** A device that is connected now moves to the person with the invitation: its place is free. */
export function planForDevice(plan: FamilyPlan, device: unknown): FamilyPlan {
  return device && plan.occupied && plan.occupied > 1
    ? { ...plan, occupied: plan.occupied - 1, devices_left: plan.devices_left + 1 }
    : plan;
}

/** The devices screen offers to give a connected device while there is a place for a person. */
export function canGiveDevice(state: typeof familyState = familyState): boolean {
  const { plan, members } = state;
  return Boolean(
    state.enabled &&
    plan &&
    members.length < plan.seats &&
    planForDevice(plan, true).devices_left > 0
  );
}

/** Most devices this person can have: what is free now plus what they already hold. */
export function maxDevicesFor(plan: FamilyPlan, member: FamilyMember | null): number {
  // Without a limit there is nothing to divide: one link has a ceiling of its own.
  return plan.capacity ? plan.devices_left + (member?.devices ?? 0) : plan.devices_left;
}

export function familyDevices(t: Translate, language: string, count: number): string {
  return t(`wa_family_devices_count_${unitPluralBucket(count, language)}`, { count });
}

export type FamilyShare = { id: number; name: string; devices: number };

/** What every person has, in the order of the invitations. */
export function familyShares(members: readonly FamilyMember[]): FamilyShare[] {
  return members.map(({ id, name, devices }) => ({ id, name, devices }));
}

export function ownDevices(plan: FamilyPlan, shares: readonly FamilyShare[]): number {
  // After a smaller plan more may be given than there is; the owner always keeps one.
  return Math.max(1, plan.capacity - shares.reduce((sum, share) => sum + share.devices, 0));
}
