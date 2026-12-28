import { describe, expect, it } from "vitest";

import { DEMO_DATASET } from "./demoDataset.js";
import { regularTrafficDepleted } from "./homeView.svelte";
import {
  expiringEndMs,
  INACTIVE_SUBSCRIPTION_FIELDS,
  previewCustomerData,
  previewDevicesData,
  previewGifts,
  previewSubscription,
  type PreviewCustomerState,
} from "./previewCustomer";
import { shellStateAttributes } from "./shellStates";

const NOW = Date.parse("2026-12-20T12:00:00Z");
const demo = DEMO_DATASET as unknown as {
  currentSubscription: Record<string, unknown>;
  webappSettings: Record<string, unknown>;
};
const data = { subscription: demo.currentSubscription, settings: demo.webappSettings };
const attributes = (state: Parameters<typeof previewCustomerData>[1], expiringMs?: number) => {
  const shown = previewCustomerData(data, state, NOW, expiringMs);
  return shellStateAttributes(shown.subscription, "home", NOW, { expiringMs });
};

describe("the customer the editor's preview draws", () => {
  it("leaves the data as they are for the demo's own", () => {
    const shown = previewCustomerData(data, "", NOW);
    // But for a paid period, where there is none: the bar of the term has nothing to show.
    const {
      last_paid_duration_days: period,
      can_topup_devices: _can,
      ...rest
    } = shown.subscription;
    const { last_paid_duration_days: own, ...before } = data.subscription;
    // And for the button for more places, an example where the customer has none.
    expect(rest).toEqual({ ...before, device_topup_example: true });
    expect(Number(period)).toBeGreaterThanOrEqual(Number(own || data.subscription.days_left || 0));
    expect(shown.settings).toBe(data.settings);
    expect(attributes("")).toEqual({
      "data-sub": "active",
      "data-traffic": "ok",
      "data-screen": "home",
    });
  });

  it("gives the shell's state from the rewritten data, never on its own", () => {
    expect(attributes("expiring")["data-sub"]).toBe("expiring");
    expect(attributes("inactive")["data-sub"]).toBe("inactive");
    expect(attributes("trial")["data-sub"]).toBe("trial");
    expect(attributes("depleted")).toMatchObject({
      "data-sub": "active",
      "data-traffic": "depleted",
    });
    // A theme's own threshold of «ending» (6 hours): still within it.
    expect(attributes("expiring", 6 * 3_600_000)["data-sub"]).toBe("expiring");
  });

  it("ends a subscription «ending soon» within a day, as the core says «Ending soon!»", () => {
    const sub = previewSubscription(data.subscription, "expiring", data.settings, NOW);
    const left = Date.parse(String(sub.end_date)) - NOW;
    expect(left).toBe(expiringEndMs(NOW) - NOW);
    expect(left).toBeLessThan(24 * 3_600_000);
    expect(sub.active).toBe(true);
    expect(String(sub.end_date_text)).toMatch(/^\d\d\.\d\d\.\d{4} \d\d:\d\d$/);
  });

  it("ends a subscription two days ago, with no access, traffic or devices", () => {
    const shown = previewCustomerData(data, "inactive", NOW);
    expect(shown.subscription).toMatchObject({
      ...INACTIVE_SUBSCRIPTION_FIELDS,
      status: "EXPIRED",
    });
    expect(shown.settings.trial_available).toBe(false);
    expect(previewDevicesData({ devices: [{ id: 1 }], current_devices: 1 }, "inactive")).toEqual({
      devices: [],
      current_devices: 0,
      max_devices: 0,
    });
    const devices = { devices: [{ id: 1 }] };
    expect(previewDevicesData(devices, "trial")).toBe(devices);
  });

  it("shows no devices, or a full list with one of them long unused", () => {
    const at = new Date(NOW).toISOString();
    const devices = {
      devices: [1, 2].map((id) => ({ id, last_connected_at: at })),
      current_devices: 2,
      max_devices: 5,
    };
    expect(previewDevicesData(devices, "devices_none", NOW)).toEqual({
      devices: [],
      current_devices: 0,
      max_devices: 5,
    });
    const full = previewDevicesData(devices, "devices_reached", NOW);
    expect(full).toMatchObject({ current_devices: 2, max_devices: 2 });
    expect(full.devices[0].last_connected_at).toBe(at);
    expect(NOW - Date.parse(full.devices[1].last_connected_at)).toBeGreaterThan(7 * 86_400_000);
    expect(devices.devices[1].last_connected_at).toBe(at);
  });

  it("draws a trial with the trial's term and traffic and nothing to top up", () => {
    const sub = previewSubscription(
      data.subscription,
      "trial",
      { trial_duration_days: 5, trial_traffic_limit_gb: 10 },
      NOW
    );
    expect(sub).toMatchObject({
      active: true,
      is_trial: true,
      provider: "trial",
      days_left: 5,
      traffic_limit: "10 GB",
      can_topup_regular_traffic: false,
      can_topup_devices: false,
    });
  });

  it("shows the button for more places to every paid customer, marked as an example", () => {
    const shown = (own: Record<string, unknown>, state: PreviewCustomerState) =>
      previewCustomerData({ subscription: { active: true, ...own }, settings: {} }, state, NOW)
        .subscription as Record<string, unknown>;
    for (const state of ["", "devices_reached", "expiring", "depleted"] as const)
      expect(shown({}, state)).toMatchObject({
        can_topup_devices: true,
        device_topup_example: true,
      });
    // A customer who has it: no example.
    expect(shown({ can_topup_devices: true }, "")).not.toHaveProperty("device_topup_example");
    for (const state of ["trial", "inactive", "devices_unlimited"] as const)
      expect(shown({}, state).can_topup_devices, state).not.toBe(true);
  });

  it("spends the whole limit of the traffic", () => {
    const sub = previewSubscription(data.subscription, "depleted", data.settings, NOW);
    expect(sub.traffic_used_bytes).toBe(sub.traffic_limit_bytes);
    expect(sub.traffic_used).toBe(demo.currentSubscription.traffic_limit);
    expect(regularTrafficDepleted(sub)).toBe(true);
    // No limit in the data: one of the demo's size.
    const unlimited = previewSubscription({ active: true }, "depleted", {}, NOW);
    expect(regularTrafficDepleted(unlimited)).toBe(true);
  });
});

describe("the customer of «Bonuses» in the editor's preview", () => {
  const source = {
    ...data,
    referral: {
      webapp_link: "https://shop.example/ref/A1",
      invited_count: 106,
      purchased_count: 106,
      received_bonus_days: 14,
      received_reward_totals: { days: 14, balance: { RUB: 7500 } },
    },
  };
  const gifts = [
    { gift_id: 1, status: "ready", activated_at: null, link: "https://shop.example/?gift=A" },
  ];

  it("has invited nobody and given nothing, the subscription as it was", () => {
    const shown = previewCustomerData(source, "bonuses_none", NOW);
    expect(shown.referral).toMatchObject({
      webapp_link: "https://shop.example/ref/A1",
      invited_count: 0,
      purchased_count: 0,
      received_bonus_days: null,
      received_reward_totals: null,
    });
    expect(shown.subscription.active).toBe(source.subscription.active);
    expect(previewGifts(gifts, "bonuses_none")).toEqual([]);
  });

  it("sees the gift opened, with no link to send any more", () => {
    const [opened] = previewGifts(gifts, "gift_opened");
    expect(opened).toMatchObject({ gift_id: 1, status: "activated", link: null });
    expect(Date.parse(String(opened.activated_at))).toBeGreaterThan(0);
    expect(previewCustomerData(source, "gift_opened", NOW).referral).toEqual(source.referral);
    expect(previewGifts(gifts, "")).toBe(gifts);
  });
});
