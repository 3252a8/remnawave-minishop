import { describe, expect, it } from "vitest";
import { supportHelpActions } from "./supportHelpActions";

const run = () => {};
const actions = (overrides: Record<string, unknown> = {}) =>
  Object.keys(
    supportHelpActions({
      t: (key: string) => key,
      settings: { subscription_guides_enabled: true },
      subscription: { active: true, traffic_limit_bytes: 10, traffic_used_bytes: 9 },
      devicesEnabled: true,
      trafficTopupUnlocked: true,
      payLabel: () => "Renew",
      openInstall: run,
      openPayment: run,
      openTrafficTopup: run,
      openDevices: run,
      openPaymentHistory: run,
      ...overrides,
    } as never)
  );

describe("support help actions", () => {
  it("offers everything the customer can use", () => {
    expect(actions()).toEqual(["install", "renew", "traffic", "devices", "payments"]);
  });

  it("leaves out what is unavailable now", () => {
    expect(actions({ trafficTopupUnlocked: false })).not.toContain("traffic");
    expect(actions({ devicesEnabled: false })).not.toContain("devices");
    expect(actions({ subscription: { active: false } })).not.toContain("install");
    expect(actions({ settings: {} })).not.toContain("install");
    // Without the guides the same button opens the connection link, as on the home screen.
    expect(
      actions({ settings: {}, subscription: { active: true, connect_url: "https://x.test" } })
    ).toContain("install");
  });
});
