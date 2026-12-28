import { describe, expect, it } from "vitest";

import {
  shellStateAttributes,
  stateThresholds,
  subscriptionState,
  trafficState,
} from "./shellStates";

const NOW = Date.parse("2026-12-18T12:00:00Z");
const hours = (count: number) => new Date(NOW + count * 3600_000).toISOString();
const GB = 1024 ** 3;

describe("the state of the subscription on the shell", () => {
  it("tells running, ending, ended, trial and none apart", () => {
    expect(subscriptionState({ active: true, end_date: hours(72) }, NOW)).toBe("active");
    expect(subscriptionState({ active: true, end_date: hours(23) }, NOW)).toBe("expiring");
    expect(subscriptionState({ active: true, end_date: hours(2), provider: "trial" }, NOW)).toBe(
      "trial"
    );
    expect(subscriptionState({ active: false, status: "EXPIRED" }, NOW)).toBe("inactive");
    expect(subscriptionState({ active: false, end_date: hours(-5) }, NOW)).toBe("inactive");
    expect(subscriptionState({ active: false, status: "INACTIVE" }, NOW)).toBe("none");
    expect(subscriptionState(null, NOW)).toBe("none");
  });

  it("tells the traffic ok, low from 80% and used up", () => {
    expect(trafficState({ traffic_limit_bytes: 100 * GB, traffic_used_bytes: 79 * GB })).toBe("ok");
    expect(trafficState({ traffic_limit_bytes: 100 * GB, traffic_used_bytes: 80 * GB })).toBe(
      "low"
    );
    expect(trafficState({ traffic_limit_bytes: 100 * GB, traffic_used_bytes: 100 * GB })).toBe(
      "depleted"
    );
    expect(trafficState({ traffic_limit_bytes: 0, traffic_used_bytes: 500 * GB })).toBe("ok");
  });

  it("gives the attributes, the screen when there is one", () => {
    expect(shellStateAttributes({ active: true, end_date: hours(72) }, "devices", NOW)).toEqual({
      "data-sub": "active",
      "data-traffic": "ok",
      "data-screen": "devices",
    });
    expect(shellStateAttributes(null, "", NOW)).not.toHaveProperty("data-screen");
  });
});

describe("a theme's own thresholds", () => {
  it("move «low» and «expiring» where the theme set them", () => {
    const now = Date.parse("2026-12-18T00:00:00Z");
    const sub = {
      active: true,
      end_date: "2026-12-19T12:00:00Z",
      traffic_used_bytes: 85,
      traffic_limit_bytes: 100,
    };
    expect(shellStateAttributes(sub, "home", now)).toMatchObject({
      "data-sub": "active",
      "data-traffic": "low",
    });
    const thresholds = stateThresholds({ "data-traffic-low": "90", "data-sub-expiring": "48" });
    expect(thresholds).toEqual({ lowShare: 0.9, expiringMs: 48 * 3_600_000 });
    expect(shellStateAttributes(sub, "home", now, thresholds)).toMatchObject({
      "data-sub": "expiring",
      "data-traffic": "ok",
    });
    expect(stateThresholds({})).toEqual({});
  });
});
