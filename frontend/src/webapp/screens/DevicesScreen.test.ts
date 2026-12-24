import { readFileSync } from "node:fs";
import { render } from "svelte/server";
import { describe, expect, it } from "vitest";

import DevicesScreen from "./DevicesScreen.svelte";

const locale: Record<string, string> = JSON.parse(
  readFileSync(new URL("../../../../locales/en.json", import.meta.url), "utf8")
);
const t = (key: string) => locale[key] || key;

describe("DevicesScreen progress semantics", () => {
  it.each(["", "04.04.2025 09:15"])(
    "renders a renamed router and only its reported subscription refresh (%s)",
    (lastRefresh) => {
      const html = render(DevicesScreen, {
        props: {
          devicesData: {
            devices: [
              {
                index: 1,
                token: "router",
                display_name: "My phone",
                default_name: "Keenetic Giga",
                custom_name: "My phone",
                device_model: "Keenetic Giga",
                device_type: "router",
                router_platform: "keenetic",
                platform: "Linux",
                platform_label: "Linux",
                os_version: "",
                user_agent: "",
                created_at: "2025-04-03T08:10:00Z",
                created_at_text: "03.04.2025 08:10",
                last_connected_at: lastRefresh ? "2025-04-04T09:15:00Z" : null,
                last_connected_at_text: lastRefresh,
                hwid_short: "",
                can_disconnect: true,
              },
            ],
          },
          devicesLoaded: true,
          subscription: { active: true },
          t,
        },
      }).body;
      expect(html).not.toContain("03.04.2025 08:10");
      expect(html.includes(locale.wa_devices_last_connected_at)).toBe(Boolean(lastRefresh));
      if (lastRefresh) expect(html).toContain(lastRefresh);
      expect(html).toContain('data-device-shape="router"');
      expect(html).toContain("lucide-router");
      expect(html).toContain("Keenetic Giga · Router · Linux");
      expect(html).toContain('data-webapp-action="open-device-disconnect"');
      expect(html).toContain('data-webapp-action="open-device-rename"');
    }
  );

  it.each([
    { current: 199, max: 200, state: "available", percent: 100 },
    { current: 200, max: 200, state: "reached", percent: 100 },
    { current: 201, max: 200, state: "reached", percent: 100 },
    { current: 3, max: 0, state: "unlimited", percent: undefined },
    { current: 3, max: null, state: "pending", percent: undefined },
  ])("renders $state for $current devices with limit $max", ({ current, max, state, percent }) => {
    const html = render(DevicesScreen, {
      props: {
        devicesData: { current_devices: current, max_devices: max, devices: [] },
        devicesLoaded: true,
        subscription: { active: true },
        t,
      },
    }).body;
    const progress = html.match(/<div[^>]*class="progress devices-progress"[^>]*>/)?.[0];
    expect(progress).toContain(`data-state="${state}"`);
    expect(progress).toContain(`aria-valuetext="${locale[`wa_devices_progress_${state}`]}"`);
    if (percent === undefined) expect(progress).not.toContain("aria-valuenow");
    else expect(progress).toContain(`aria-valuenow="${percent}"`);
    expect(html).toContain('role="status"');
    expect(html).toContain(locale[`wa_devices_progress_${state}`]);
  });

  it.each([
    { current: 4, allowed: true, message: "wa_devices_progress_available" },
    { current: 5, allowed: true, message: "wa_devices_progress_reached_topup" },
    { current: 6, allowed: true, message: "wa_devices_progress_reached_topup" },
    { current: 5, allowed: false, message: "wa_device_topup_unavailable_balance_recurring" },
  ])(
    "shows the purchase path at $current of 5 when allowed=$allowed",
    ({ current, allowed, message }) => {
      const html = render(DevicesScreen, {
        props: {
          devicesData: { current_devices: current, max_devices: 5 },
          devicesLoaded: true,
          subscription: {
            active: true,
            can_topup_devices: allowed,
            device_topup_unavailable_reason: allowed ? null : "balance_recurring",
          },
          t,
        },
      }).body;
      expect(html.includes('data-webapp-action="open-device-topup"')).toBe(allowed);
      expect(html).toContain(locale[message]);
    }
  );

  it.each(["no_purchasable_packages", "missing_tariff", "tariffs_unavailable"])(
    "keeps catalog details such as %s out of the device summary",
    (reason) => {
      const html = render(DevicesScreen, {
        props: {
          devicesData: { current_devices: 5, max_devices: 5 },
          devicesLoaded: true,
          subscription: {
            active: true,
            can_topup_devices: false,
            device_topup_unavailable_reason: reason,
          },
          t,
        },
      }).body;
      expect(html).toContain(locale.wa_devices_progress_reached);
      expect(html).not.toContain(locale[`wa_device_topup_unavailable_${reason}`]);
      expect(html).not.toContain('data-webapp-action="open-device-topup"');
    }
  );

  it("stays pending while the first device load has not completed", () => {
    const html = render(DevicesScreen, {
      props: {
        devicesData: { current_devices: 3, max_devices: 3, devices: [] },
        devicesLoaded: false,
        devicesBusy: true,
        subscription: { active: true },
        t,
      },
    }).body;
    expect(html).toContain('data-state="pending"');
    expect(html).not.toContain('data-state="reached"');
    expect(html).not.toContain("aria-valuenow");
    expect(html).toContain("width: 0%");
  });
});
