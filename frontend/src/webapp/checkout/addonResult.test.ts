import { describe, expect, it } from "vitest";
import type { BillingOptionsResponse, DeviceTopupOptions, PlanView } from "$lib/webapp/types.js";
import { addonResult, deviceAddonLimit, trafficAddonLimit } from "./addonResult.js";

const GB = 1024 ** 3;
const devices = (current_limit: unknown) => ({ current_limit }) as unknown as DeviceTopupOptions;
const options = (value: Record<string, unknown>) => value as unknown as BillingOptionsResponse;
const pack = (value: Partial<PlanView>) => value as PlanView;

describe("what an add-on purchase leads to", () => {
  it("adds devices to the limit the server names", () => {
    const limit = deviceAddonLimit(devices(3));
    expect(addonResult(limit, pack({ device_count: 3, months: 1 }))).toEqual({
      kind: "devices",
      from: 3,
      to: 6,
    });
    // Older payloads repeat the count in `months` only.
    expect(addonResult(limit, pack({ months: 1 }))?.to).toBe(4);
  });

  it("shows no sum for unlimited and unknown devices or a renewal", () => {
    for (const value of [0, null, undefined, ""]) {
      expect(deviceAddonLimit(devices(value))).toBeNull();
    }
    expect(deviceAddonLimit(null)).toBeNull();
    expect(addonResult(null, pack({ device_count: 1 }))).toBeNull();
    expect(addonResult({ kind: "devices", units: 3 }, null)).toBeNull();
    expect(
      addonResult({ kind: "devices", units: 3 }, pack({ device_count: 2, renewal: true }))
    ).toBeNull();
  });

  it("adds gigabytes to the subscription's own traffic limit", () => {
    const limit = trafficAddonLimit(false, options({}), { traffic_limit_bytes: 150 * GB });
    expect(addonResult(limit, pack({ traffic_gb: 50, months: 50 }))).toEqual({
      kind: "traffic",
      from: 150,
      to: 200,
    });
    expect(trafficAddonLimit(false, null, { traffic_limit_bytes: 0 })).toBeNull();
    expect(trafficAddonLimit(false, null, {})).toBeNull();
    expect(
      trafficAddonLimit(false, null, {
        traffic_limit_bytes: 150 * GB,
        regular_unlimited_override: true,
      })
    ).toBeNull();
  });

  it("takes premium traffic from the options, then from the profile", () => {
    const profile = { premium_limit_bytes: 25 * GB, premium_traffic_limited: true };
    const fresh = options({ premium_limit_bytes: 30 * GB, premium_traffic_limited: true });
    expect(trafficAddonLimit(true, fresh, profile)).toEqual({
      kind: "premium_traffic",
      units: 30,
    });
    expect(trafficAddonLimit(true, options({}), profile)?.units).toBe(25);
    // Nothing yet is still a limit: "0 → 10 GB".
    const empty = options({ premium_limit_bytes: 0, premium_traffic_limited: true });
    expect(addonResult(trafficAddonLimit(true, empty, {}), pack({ traffic_gb: 10 }))).toEqual({
      kind: "premium_traffic",
      from: 0,
      to: 10,
    });
    for (const unlimited of [
      { premium_unlimited_override: true, premium_limit_bytes: 30 * GB },
      { premium_traffic_limited: false, premium_limit_bytes: 0 },
    ]) {
      expect(trafficAddonLimit(true, options(unlimited), {})).toBeNull();
    }
  });

  it("counts the gigabytes a promo code adds, devices stay as bought", () => {
    const traffic = { kind: "traffic", units: 150 } as const;
    expect(addonResult(traffic, pack({ traffic_gb: 50 }), 1.5)?.to).toBe(225);
    expect(addonResult({ kind: "devices", units: 3 }, pack({ device_count: 1 }), 2)?.to).toBe(4);
  });
});
