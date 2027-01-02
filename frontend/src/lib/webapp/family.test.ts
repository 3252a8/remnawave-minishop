import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  canGiveDevice,
  familyAvailable,
  familyErrorKey,
  familyShares,
  familyState,
  loadFamily,
  maxDevicesFor,
  ownDevices,
  planForDevice,
  resetFamily,
  type FamilyMember,
  type FamilyPlan,
} from "./family.svelte.js";
import { homeCare } from "./homeCare.js";
import {
  isSharedSubscription,
  isUnpaidSubscription,
  ownTariffKey,
  yieldsToPurchase,
} from "./subscriptionSources.js";
import { subscriptionState } from "./shellStates.js";
import { resolvePrimaryPayActionLabel } from "./primaryPayActionLabel.js";
import { checkoutEndDate } from "../checkout/endDate.js";
import { peopleColors } from "./familyColors.js";
import { referralStartParam } from "./launchParams.js";

const plan: FamilyPlan = {
  tariff_title: "Basic",
  seats: 2,
  capacity: 5,
  occupied: 2,
  devices_left: 1,
  premium_title: null,
  bigger_tariff_title: null,
  bigger_tariff_seats: null,
  bigger_tariff_devices: null,
};
const member = (id: number, devices: number): FamilyMember => ({
  id,
  name: `Person ${id}`,
  status: "active",
  devices,
  occupied: 1,
  share_premium: false,
  invite_expires_at: null,
  url: null,
  telegram_url: null,
  choose_until: null,
  old_device: null,
});
const shared = { provider: "family", active: true, end_date: "2027-01-03T00:00:00Z" };

describe("shared access", () => {
  beforeEach(() => {
    Object.assign(familyState, { enabled: true, plan, members: [], loaded: false, access: null });
  });

  it("divides the devices between the owner and the people", () => {
    const members = [member(1, 2)];
    expect(ownDevices(plan, familyShares(members))).toBe(3);
    expect(maxDevicesFor(plan, members[0]!)).toBe(3);
    expect(maxDevicesFor(plan, null)).toBe(1);
  });

  it("frees the place of a device that moves to the person, but never the last one", () => {
    expect(planForDevice(plan, { token: "a" }).devices_left).toBe(2);
    expect(planForDevice({ ...plan, occupied: 1 }, { token: "a" }).devices_left).toBe(1);
    expect(planForDevice(plan, null)).toBe(plan);
  });

  it("offers to give a device only while there is a place for a person", () => {
    expect(canGiveDevice()).toBe(true);
    familyState.plan = { ...plan, devices_left: 0 };
    expect(canGiveDevice()).toBe(true);
    familyState.members = [member(1, 1), member(2, 1)];
    expect(canGiveDevice()).toBe(false);
  });

  it("keeps the section for people invited before sharing was turned off", () => {
    familyState.enabled = false;
    expect(familyAvailable()).toBe(false);
    familyState.members = [member(1, 1)];
    expect(familyAvailable()).toBe(true);
    expect(canGiveDevice()).toBe(false);
  });

  it("keeps one device for the owner when more is given than a smaller plan has", () => {
    expect(ownDevices({ ...plan, capacity: 3 }, familyShares([member(1, 2), member(2, 2)]))).toBe(
      1
    );
  });

  it("has one ceiling for everybody on a plan without a limit", () => {
    const free = { ...plan, capacity: 0, devices_left: 10 };
    expect(maxDevicesFor(free, member(1, 4))).toBe(10);
  });

  it("offers nothing that may be in use while the panel does not answer", () => {
    expect(planForDevice({ ...plan, occupied: null, devices_left: 0 }, {}).devices_left).toBe(0);
  });

  it("forgets the previous account but not the invitation", () => {
    Object.assign(familyState, { token: "T", view: "list", members: [member(1, 1)], visits: 2 });
    resetFamily();
    expect([familyState.token, familyState.view, familyState.visits]).toEqual(["T", "", 0]);
    expect([familyState.members, familyState.plan]).toEqual([[], null]);
  });

  it("names only the errors it has a text for", () => {
    expect(familyErrorKey({ error: "family_full" })).toBe("wa_family_full");
    expect(familyErrorKey({ error: "boom" })).toBe("wa_family_failed");
    expect(familyErrorKey({ error: "family_panel_unavailable" })).toBe(
      "wa_family_panel_unavailable"
    );
    expect(familyErrorKey(null)).toBe("wa_family_failed");
  });

  it("shows the newest answer when two requests overlap", async () => {
    let finishFirst: (value: unknown) => void = () => {};
    const answer = (enabled: boolean) => ({
      ok: true,
      enabled,
      plan: null,
      members: [],
      access: null,
    });
    const api = vi
      .fn()
      .mockReturnValueOnce(new Promise((resolve) => (finishFirst = resolve)))
      .mockResolvedValueOnce(answer(true));
    const first = loadFamily(api as never);
    await loadFamily(api as never);
    finishFirst(answer(false));
    await first;
    expect(familyState.enabled).toBe(true);
    expect(familyState.loading).toBe(false);
  });
});

describe("colours of the people", () => {
  it("leaves out what looks like the accent of the shop", () => {
    expect(peopleColors("#ff7a00")).not.toContain("#e08b35");
    expect(peopleColors("#ff7a00")).toContain("#4a93e0");
    expect(peopleColors("#2f80ed")).not.toContain("#4a93e0");
    expect(peopleColors("#00fe7a")).not.toContain("#2fa5a5");
  });

  it("keeps them all for a grey or unknown accent", () => {
    expect(peopleColors("#dddddd")).toHaveLength(6);
    expect(peopleColors("")).toHaveLength(6);
  });
});

describe("a subscription of somebody else", () => {
  it("is neither a trial nor a free grant, and gives way to a purchase", () => {
    expect(isSharedSubscription(shared)).toBe(true);
    expect(isUnpaidSubscription(shared)).toBe(false);
    expect(yieldsToPurchase(shared)).toBe(true);
    expect(yieldsToPurchase({ provider: "platega" })).toBe(false);
  });

  it("does not ask this customer to renew", () => {
    const now = Date.parse("2027-01-02T12:00:00Z");
    expect(subscriptionState(shared, now)).toBe("active");
    expect(subscriptionState({ ...shared, provider: "platega" }, now)).toBe("expiring");
    expect(
      resolvePrimaryPayActionLabel({
        appSettings: {},
        selectedPlan: null,
        subscription: shared,
        t: (key) => key,
        trafficMode: false,
      })
    ).toBe("wa_family_own_plan_action");
  });

  it("leads to a plan of their own, not to the one of the owner", () => {
    expect(ownTariffKey({ ...shared, tariff_key: "basic" })).toBeNull();
    expect(ownTariffKey({ provider: "platega", tariff_key: "basic" })).toBe("basic");
    const ended = { subscription: { ...shared, active: false }, input: {} };
    expect(homeCare(ended as never)).toMatchObject({ state: "ended", action: "choose" });
  });

  it("starts an own plan from the payment", () => {
    const now = new Date("2027-01-02T00:00:00Z");
    const end = checkoutEndDate(
      { months: 1, duration_days: 30 } as never,
      { ...shared, end_date: "2027-06-01T00:00:00Z" } as never,
      now
    );
    expect(end?.toISOString()).toBe("2027-02-01T00:00:00.000Z");
  });

  it("does not take the link for an invitation of the referral program", () => {
    expect(referralStartParam(`family_${"F".repeat(43)}`)).toBe("");
  });
});
