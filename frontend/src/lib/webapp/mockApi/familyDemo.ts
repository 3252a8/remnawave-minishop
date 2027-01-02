import type { components } from "$lib/api/openapi.generated.js";
import { sampleSubscriptionFields } from "../../checkout/sampleSubscription";
import { jsonBody } from "../demoMockRuntime.js";
import { demoAvatarUrl } from "../demoAvatars.js";
import { DEV_MOCK } from "../previewMock.js";
import { demoUserBrief } from "./adminLists.js";

/**
 * Sharing in the demo and its states for screenshots (`?family_demo=`). For the owner: `empty`,
 * `people`, `full`, `excess` after a smaller tariff, `overgiven` after the bought devices have
 * ended, `joined`, `accepting`, `unlimited` and `unlimited-empty` on a tariff without a device
 * limit, `capped` and `capped-empty` where such a tariff limits each person and has a traffic
 * limit, `many` people, `unavailable` on a tariff without places, `noplan`, `ended` and `gone`
 * when the tariff was deleted. For the invited person: `member`, `member-unlimited`,
 * `member-traffic`, `paused`, `invitation`, `invitation-traffic`, `conflict`, `used`, `offline` (the first request fails) and `lost` (every one).
 */
type Schemas = components["schemas"];
type Member = Schemas["FamilyMemberView"];
type AdminMember = Schemas["AdminFamilyMemberOut"];

const DAY = 86_400_000;
const OWNER = "Алексей";
const ownerAvatar = () => demoAvatarUrl({ telegram_id: 41 }, 160);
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
  closes_at: null,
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

const plan: Omit<Schemas["FamilyPlanView"], "tariff_title"> = {
  seats: 2,
  capacity: 5,
  occupied: 2,
  person_limit: 0,
  shares_traffic: false,
  devices_left: 0,
  premium_title: "LTE",
};
const offer: Schemas["FamilyOfferView"] = {
  tariff_title: "Plus",
  seats: 4,
  devices: 10,
  person_limit: 0,
};

let accepted = false;
/** Whoever accepted the invitation has access from then on. */
function demoState(): string {
  if (typeof window === "undefined") return "";
  const demo = new URLSearchParams(window.location.search).get("family_demo") || "";
  return demo.startsWith("invitation") && accepted ? "member" : demo;
}

const russian = () => DEV_MOCK.data.user?.language_code !== "en";
/** What the invited person has: one of the two given devices is connected. */
const RECEIVED = { devices: 2, occupied: 1 };
const received = (demo: string) =>
  demo === "member-unlimited" ? { devices: 0, occupied: 3 } : RECEIVED;
/** The smaller limit of `overgiven` is less than what was given. */
const capacityOf = (demo: string) =>
  demo === "overgiven" ? 3 : demo === "many" ? 40 : plan.capacity;
const isReceiver = (demo: string) => demo.startsWith("member") || demo === "paused";
const isCapped = (demo: string) => demo.startsWith("capped");
const isUnlimited = (demo: string) => demo.startsWith("unlimited") || isCapped(demo);
/** One traffic limit for the owner and their people. */
const sharesTraffic = (demo: string) => isCapped(demo) || demo.endsWith("-traffic");
const PERSON_LIMIT = 3;
/** The smaller tariff of `excess` has one place for two people. */
const seatsOf = (demo: string) =>
  isUnlimited(demo) ? 3 : ({ unavailable: 0, excess: 1, many: 12 }[demo] ?? plan.seats);
/** The old device of a person who has moved still counts for the owner. */
const ownDevicesInUse = (demo: string) =>
  demo === "joined" ? 3 : ["excess", "overgiven"].includes(demo) ? 1 : (plan.occupied ?? 0);
const givenDevices = (list: readonly Member[]) => list.reduce((sum, item) => sum + item.devices, 0);

let people: Member[] | null = null;
let nextId = 100;
let reads = 0;

function initialPeople(demo: string): Member[] {
  const [mom, friend, father] = russian() ? ["Мама", "Аня", "Папа"] : ["Mom", "Ann", "Dad"];
  if (demo.endsWith("empty") || ["unavailable", "noplan"].includes(demo) || isReceiver(demo))
    return [];
  if (demo === "capped") return [person(1, mom!, PERSON_LIMIT, 2), person(2, friend!, 1, 1)];
  if (demo === "unlimited")
    return [person(1, mom!, 0, 4), person(2, friend!, 2, 1), invitation(3, father!, 0)];
  if (demo === "many")
    return Array.from({ length: 10 }, (_, index) =>
      person(index + 1, `${[mom, friend, father][index % 3]} ${index + 1}`, (index % 4) + 1, 1)
    );
  if (demo === "overgiven")
    return [person(1, mom!, 2, 1), { ...person(2, friend!, 2, 1), closes_at: inDays(7) }];
  if (demo === "accepting") return [invitation(1, mom!, 2)];
  if (demo === "full") return [person(1, mom!, 2, 1), invitation(2, friend!, 1)];
  if (demo === "excess")
    return [
      person(1, mom!, 2, 1),
      { ...person(2, friend!, 1, 1), closes_at: inDays(7) },
      { ...person(3, father!, 1, 1), closes_at: inDays(7) },
    ];
  if (demo === "joined") {
    const device = (DEV_MOCK.data.devices?.devices as { token?: string }[] | undefined)?.at(-1);
    return [{ ...person(1, mom!, 2, 1), old_device: { token: device?.token ?? "", name: "" } }];
  }
  return [person(1, mom!, 2, 1)];
}

/** The profile of `/me` in the shown state; untouched without the parameter. */
export function familyDemoProfile<T extends object>(data: T): T {
  const demo = demoState();
  if (!demo) return data;
  const { settings, subscription } = data as { settings?: object; subscription?: object };
  const term = {
    ...subscription,
    ...sampleSubscriptionFields(40, new Date(), russian() ? "ru" : "en"),
    ...(sharesTraffic(demo) ? {} : { traffic_limit: "0 GB", traffic_limit_bytes: 0 }),
  };
  const ended = {
    ...sampleSubscriptionFields(-3, new Date(), russian() ? "ru" : "en"),
    active: false,
    status: "EXPIRED",
  };
  const invited = demo.startsWith("invitation") || ["offline", "lost"].includes(demo);
  if (!isReceiver(demo)) return { ...data, subscription: { ...term, ...(invited ? ended : {}) } };
  const paused = demo === "paused";
  return {
    ...data,
    settings: { ...settings, trial_available: false },
    shared_access: { owner_name: OWNER, owner_avatar_url: ownerAvatar(), paused },
    subscription: {
      ...term,
      provider: "family",
      auto_renew_available: false,
      auto_renew_enabled: false,
      can_topup_devices: false,
      can_topup_traffic: false,
      can_topup_regular_traffic: false,
      can_topup_premium_traffic: false,
      ...(paused ? ended : {}),
    },
  };
}

/** The devices screen of either side: its limit is what the other one has left or given. */
export function familyDemoDevices<T>(data: T): T {
  const demo = demoState();
  if (!demo || !data || typeof data !== "object") return data;
  const { devices = [] } = data as { devices?: unknown[] };
  people ??= initialPeople(demo);
  const used = isReceiver(demo) ? received(demo).occupied : ownDevicesInUse(demo);
  if (demo === "noplan") return data;
  const limit = isReceiver(demo)
    ? received(demo).devices
    : isUnlimited(demo)
      ? 0
      : Math.max(1, capacityOf(demo) - givenDevices(people));
  return {
    ...data,
    devices: devices.slice(0, used),
    current_devices: Math.min(used, devices.length),
    max_devices: limit,
    max_devices_label: limit ? String(limit) : "∞",
  };
}

/** `noplaces`: sharing is on, and no tariff of the shop has places for other people. */
export const familyDemoAlerts = () =>
  demoState() === "noplaces"
    ? [
        {
          id: "family_access_no_places",
          severity: "warning",
          sections: ["settings", "tariffs"],
          message_key: "family_access_no_places",
          params: {},
        },
      ]
    : [];

/** What is too much for the smaller tariff: people or devices. */
function excessOf(demo: string, list: readonly Member[]): Schemas["FamilyExcessView"] | null {
  const many = demo === "excess" ? Math.max(0, list.length - seatsOf(demo)) : 0;
  const devices = demo === "overgiven" ? Math.max(0, givenDevices(list) - capacityOf(demo) + 1) : 0;
  return many || devices ? { people: many, devices, until: inDays(7) } : null;
}

function planOf(demo: string, list: readonly Member[]): Schemas["FamilyPlanView"] {
  const occupied = ownDevicesInUse(demo);
  const free = isUnlimited(demo);
  return {
    ...plan,
    tariff_title: String(DEV_MOCK.data.subscription?.tariff_name || "Basic"),
    seats: seatsOf(demo),
    capacity: free ? 0 : capacityOf(demo),
    person_limit: isCapped(demo) ? PERSON_LIMIT : 0,
    shares_traffic: sharesTraffic(demo),
    occupied,
    devices_left: free
      ? isCapped(demo)
        ? PERSON_LIMIT
        : 1000
      : Math.max(0, capacityOf(demo) - givenDevices(list) - Math.max(1, occupied)),
  };
}

export function familyDemoResponse(path: string, options: RequestInit | undefined): unknown {
  if (!path.startsWith("/family")) return undefined;
  const demo = demoState();
  const nothing = {
    active: false,
    plan: null,
    offer: null,
    excess: null,
    members: [],
    access: null,
  };
  if (!demo && path === "/family") return { ok: true, enabled: false, ...nothing };
  people ??= initialPeople(demo);
  const body = options?.body ? (jsonBody(options) as Record<string, unknown>) : {};
  if (path === "/family") {
    // The other person accepts while the owner still shows them the code.
    if (demo === "accepting" && ++reads > 2)
      people = people.map((item) => ({ ...person(item.id, item.name, item.devices, 1) }));
    if (isReceiver(demo))
      return {
        ok: true,
        enabled: true,
        ...nothing,
        access: {
          owner_name: OWNER,
          owner_avatar_url: ownerAvatar(),
          ...received(demo),
          ...(demo === "paused" ? { occupied: null } : {}),
          share_premium: demo.startsWith("member"),
          shares_traffic: sharesTraffic(demo),
          ends_at: inDays(40),
        },
      };
    const excess = excessOf(demo, people);
    return {
      ok: true,
      enabled: true,
      active: demo !== "ended" && demo !== "noplan",
      plan: ["ended", "noplan", "gone"].includes(demo) ? null : planOf(demo, people),
      offer: isUnlimited(demo) || ["ended", "gone", "many"].includes(demo) ? null : offer,
      excess,
      members: people.map((item) => ({ ...item, closes_at: excess ? item.closes_at : null })),
      access: null,
    };
  }
  if (path === "/family/invitation" && (demo === "lost" || (demo === "offline" && ++reads === 1)))
    return { ok: false, error: "network" };
  if (path === "/family/invitation" && demo === "used")
    return { ok: false, error: "family_link_used" };
  if (path === "/family/invitation")
    return {
      ok: true,
      invitation: {
        owner_name: OWNER,
        owner_avatar_url: ownerAvatar(),
        devices: 2,
        share_premium: false,
        shares_traffic: sharesTraffic(demo),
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
  if (path === "/family/accept") accepted = true;
  if (path === "/family/close") people = people.filter((item) => item.id !== body.id);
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
    returns_devices: true,
    share_premium: false,
    person: brief(userId),
    joined_at: userId ? inDays(-20 - id) : null,
    invite_expires_at: userId ? null : inDays(2),
    closes_at: null,
    ...patch,
  };
}

/** The demo customers, in the order the users list shows them. */
function adminFamilies(ids: readonly number[]): Schemas["AdminFamilyOut"][] {
  const ru = russian();
  const name = (inRussian: string, english: string) => (ru ? inRussian : english);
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
        adminMember(14, name("Папа", "Dad"), ids[12] ?? null, { closes_at: inDays(5) }),
      ],
    ],
    [
      9,
      "",
      0,
      [
        adminMember(15, name("Коллега", "Colleague"), ids[13] ?? null, {
          paused: true,
          returns_devices: false,
        }),
      ],
    ],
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
