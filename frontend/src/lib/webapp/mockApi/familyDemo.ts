import type { components } from "$lib/api/openapi.generated.js";
import { jsonBody } from "../demoMockRuntime.js";
import { DEV_MOCK } from "../previewMock.js";
import { demoUserBrief } from "./adminLists.js";

/**
 * Sharing in the demo and its states for screenshots (`?family_demo=`): `people`, `empty`, `full`, `choose`, `joined`, `accepting`, `unavailable` for the owner, `ended` once their plan is over, `member` and `paused`
 * for the invited person, `invitation`, `offline` (the first request fails) and `conflict` for an opened link.
 */
type Schemas = components["schemas"];
type Member = Schemas["FamilyMemberView"];
type AdminMember = Schemas["AdminFamilyMemberOut"];

const DAY = 86_400_000;
const OWNER = "Алексей";
const inDays = (days: number) => new Date(Date.now() + days * DAY).toISOString();
const invitation = (id: number, name: string, devices: number, share_premium = false): Member => ({
  id,
  name,
  status: "invited",
  devices,
  occupied: null,
  share_premium,
  invite_expires_at: inDays(3),
  url: `https://example.com/?family=${"F".repeat(43)}`,
  telegram_url: `https://t.me/minishop_demo_bot?start=family_${"F".repeat(43)}`,
  choose_until: null,
  old_device: null,
});
const person = (id: number, name: string, devices: number, occupied: number): Member => ({
  ...invitation(id, name, devices),
  status: "active",
  occupied,
  invite_expires_at: null,
  url: null,
  telegram_url: null,
});

const plan: Schemas["FamilyPlanView"] = {
  tariff_title: "Basic",
  seats: 2,
  capacity: 5,
  occupied: 2,
  devices_left: 0,
  premium_title: "LTE",
  bigger_tariff_title: "Plus",
  bigger_tariff_seats: 4,
  bigger_tariff_devices: 10,
};

const demoState = () =>
  typeof window === "undefined"
    ? ""
    : new URLSearchParams(window.location.search).get("family_demo") || "";

let people: Member[] | null = null;
let nextId = 100;
let reads = 0;

function initialPeople(demo: string): Member[] {
  const ru = DEV_MOCK.data.user?.language_code !== "en";
  const [mom, friend, father] = ru ? ["Мама", "Аня", "Папа"] : ["Mom", "Ann", "Dad"];
  if (demo === "empty" || demo === "unavailable") return [];
  if (demo === "accepting") return [invitation(1, mom!, 2)];
  if (demo === "full") return [person(1, mom!, 2, 1), invitation(2, friend!, 1)];
  if (demo === "choose")
    return [person(1, mom!, 2, 1), person(2, friend!, 1, 1), person(3, father!, 1, 1)].map(
      (item) => ({ ...item, choose_until: inDays(7) })
    );
  if (demo === "joined") {
    const device = (DEV_MOCK.data.devices?.devices as { token?: string }[] | undefined)?.at(-1);
    return [{ ...person(1, mom!, 2, 1), old_device: { token: device?.token ?? "", name: "" } }];
  }
  return [person(1, mom!, 2, 1)];
}

/** The profile of `/me` in the shown state; untouched without the parameter. */
export function familyDemoProfile<T extends object>(data: T): T {
  const demo = demoState();
  if (demo !== "member" && demo !== "paused") return data;
  const { settings, subscription } = data as { settings?: object; subscription?: object };
  const paused = demo === "paused";
  return {
    ...data,
    settings: { ...settings, trial_available: false },
    shared_access: { owner_name: OWNER, paused },
    subscription: {
      ...subscription,
      provider: "family",
      auto_renew_available: false,
      auto_renew_enabled: false,
      can_topup_devices: false,
      can_topup_traffic: false,
      can_topup_regular_traffic: false,
      can_topup_premium_traffic: false,
      ...(paused ? { active: false, status: "EXPIRED" } : {}),
    },
  };
}

export function familyDemoResponse(path: string, options: RequestInit | undefined): unknown {
  if (!path.startsWith("/family")) return undefined;
  const demo = demoState();
  if (!demo) return { ok: true, enabled: false, plan: null, members: [], access: null };
  people ??= initialPeople(demo);
  const body = options?.body ? (jsonBody(options) as Record<string, unknown>) : {};
  const given = () => people!.reduce((sum, item) => sum + item.devices, 0);
  if (path === "/family") {
    // The other person accepts while the owner still shows them the code.
    if (demo === "accepting" && ++reads > 2)
      people = people.map((item) => ({ ...person(item.id, item.name, item.devices, 1) }));
    const shared = demo === "member" || demo === "paused";
    return {
      ok: true,
      enabled: !shared,
      plan:
        shared || demo === "ended"
          ? null
          : {
              ...plan,
              seats: demo === "unavailable" ? 0 : plan.seats,
              devices_left: Math.max(0, plan.capacity - given() - (plan.occupied ?? 0)),
            },
      members: people,
      access: shared
        ? {
            owner_name: OWNER,
            devices: 2,
            occupied: 1,
            share_premium: false,
            ends_at: inDays(40),
          }
        : null,
    };
  }
  if (path === "/family/invitation" && demo === "offline" && ++reads === 1)
    return { ok: false, error: "network" };
  if (path === "/family/invitation")
    return {
      ok: true,
      invitation: {
        owner_name: OWNER,
        devices: 2,
        share_premium: false,
        conflict: demo === "conflict" ? "family_own_subscription" : "",
        own_subscription_ends_at: demo === "conflict" ? inDays(70) : null,
      },
    };
  if (path === "/family/invite")
    people = [
      ...people,
      invitation(++nextId, String(body.name), Number(body.devices), Boolean(body.share_premium)),
    ];
  if (path === "/family/member")
    people = people.map((item) =>
      item.id === body.id
        ? {
            ...item,
            name: String(body.name),
            devices: Number(body.devices),
            share_premium: Boolean(body.share_premium),
          }
        : item
    );
  if (path === "/family/close") people = people.filter((item) => item.id !== body.id);
  if (path === "/family/keep") {
    const ids = body.ids as number[];
    people = people
      .filter((item) => ids.includes(item.id))
      .map((item) => ({ ...item, choose_until: null }));
  }
  return { ok: true };
}

const brief = (userId: number | null) =>
  demoUserBrief(userId) as Schemas["AdminUserBriefOut"] | null;

/** The list of the administrator and the block of a customer's card: always in the demo. */
function adminMember(
  id: number,
  name: string,
  userId: number | null,
  patch: Partial<Schemas["AdminFamilyMemberOut"]> = {}
): Schemas["AdminFamilyMemberOut"] {
  return {
    id,
    name,
    status: userId ? "active" : "invited",
    paused: false,
    devices: 1,
    share_premium: false,
    person: brief(userId),
    joined_at: userId ? inDays(-20 - id) : null,
    invite_expires_at: userId ? null : inDays(2),
    choose_until: null,
    ...patch,
  };
}

/** The demo customers, in the order the users list shows them. */
function adminFamilies(ids: readonly number[]): Schemas["AdminFamilyOut"][] {
  const ru = DEV_MOCK.data.user?.language_code !== "en";
  const name = (russian: string, english: string) => (ru ? russian : english);
  const rows: [owner: number, tariff: string, capacity: number, members: AdminMember[]][] = [
    [
      7,
      "Basic",
      5,
      [
        adminMember(11, name("Мама", "Mom"), ids[10] ?? null, { devices: 2 }),
        adminMember(12, name("Аня", "Ann"), null),
      ],
    ],
    [
      8,
      "Plus",
      10,
      [
        adminMember(13, name("Брат", "Brother"), ids[11] ?? null, {
          devices: 3,
          share_premium: true,
        }),
        adminMember(14, name("Папа", "Dad"), ids[12] ?? null, { choose_until: inDays(5) }),
      ],
    ],
    [9, "", 0, [adminMember(15, name("Коллега", "Colleague"), ids[13] ?? null, { paused: true })]],
  ];
  return rows.flatMap(([owner, tariff_title, capacity, members]) => {
    const person = brief(ids[owner] ?? null);
    return person ? [{ owner: person, tariff_title, ends_at: inDays(40), capacity, members }] : [];
  });
}

export function familyAdminDemoResponse(
  path: string,
  query: URLSearchParams,
  userIds: readonly number[]
): unknown {
  const families = adminFamilies(userIds);
  if (path === "/admin/family") {
    const wanted = (query.get("q") || "").toLowerCase();
    const found = families.filter((family) =>
      JSON.stringify(family).toLowerCase().includes(wanted)
    );
    return {
      ok: true,
      families: found,
      total: found.length,
      page_size: 25,
      totals: { owners: 3, active: 4, invited: 1, own_subscription: 2 },
    };
  }
  const card = path.match(/^\/admin\/users\/(-?\d+)\/family(?:\/(\d+)\/close)?$/);
  if (!card) return undefined;
  const userId = Number(card[1]);
  const closed = Number(card[2] || 0);
  const own = families.find((family) => family.owner.user_id === userId);
  const giver = families.find((family) =>
    family.members.some((member) => member.person?.user_id === userId)
  );
  const received = giver?.members.find((member) => member.person?.user_id === userId);
  return {
    ok: true,
    given: (own?.members ?? []).filter((member) => member.id !== closed),
    received: received && received.id !== closed ? received : null,
    owner: giver?.owner ?? null,
  };
}
