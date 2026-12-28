import { readFileSync } from "node:fs";
import { render } from "svelte/server";
import { describe, expect, it } from "vitest";

import { themeScreenLayout } from "$lib/webapp/screenLayout";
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

describe("DevicesScreen with the parameters of a theme", () => {
  const device = {
    index: 1,
    token: "phone",
    display_name: "Pixel 9",
    platform_label: "Android 15",
    user_agent: "Happ/3.1.0",
    device_type: "phone" as const,
    router_platform: null,
    default_name: "Pixel 9",
    custom_name: null,
    device_model: "Pixel 9",
    platform: "Android",
    os_version: "15",
    created_at: null,
    created_at_text: "03.04.2025 08:10",
    last_connected_at: null,
    last_connected_at_text: "",
    hwid_short: "abcd",
    can_disconnect: true,
  };
  function screen(devices: Record<string, unknown>, props: Record<string, unknown> = {}) {
    return render(DevicesScreen, {
      props: {
        devicesData: { current_devices: 1, max_devices: 3, devices: [device] },
        devicesLoaded: true,
        subscription: { active: true },
        devicesLayout: themeScreenLayout({ layout: { devices } }).devices,
        t,
        ...props,
      },
    }).body;
  }

  it("shows the chosen fields and keeps an action off the card in the device's window", () => {
    const html = screen({
      params: { list: { fields: ["created"], icon: false, actions: ["rename"] } },
    });
    expect(html).toContain("03.04.2025 08:10");
    expect(html).not.toContain("Android 15");
    expect(html).not.toContain("abcd");
    expect(html).not.toContain('class="device-icon"');
    expect(html).toContain('data-webapp-action="open-device-rename"');
    expect(html).not.toContain('data-webapp-action="open-device-disconnect"');
    expect(html).toContain('data-webapp-action="open-device"');
    // Both on the card: nothing to open.
    expect(screen({})).not.toContain('data-webapp-action="open-device"');
  });

  /** The words of a part of the page as a customer reads them, whitespace apart. */
  const words = (html: string) =>
    html
      .replace(/<!--.*?-->/g, "")
      .replace(/<[^>]+>/g, " ")
      .replace(/\s+/g, " ");
  const own = (summary: string, props: Record<string, unknown> = {}, params = {}) =>
    screen({ variant: { summary }, params: { summary: params } }, props);
  const connect = { openConnect: () => {} };
  const bought = { subscription: { active: true, can_topup_devices: true } };

  it("every view says how many places are taken, to a screen reader as well", () => {
    for (const view of ["seats", "stage", "line"]) {
      const html = own(view);
      expect(html).toContain(t("wa_devices_count"));
      expect(words(html)).toContain(t("wa_devices_places_free"));
    }
    expect(words(own("number"))).toContain(t("wa_devices_taken"));
    expect(words(own("number", {}, { count: false }))).not.toContain(t("wa_devices_taken"));
  });

  it.each(["seats", "number", "stage", "line"])(
    "«%s» has the action of the state, each with its words",
    (view) => {
      const has = (html: string, action: string) =>
        html.split('data-webapp-action="' + action + '"').length - 1;
      const none = {
        ...connect,
        devicesData: { current_devices: 0, max_devices: 3, devices: [] },
      };
      // Nothing connected: the way to connect the first one, the main button.
      expect(own(view, none)).toMatch(
        /class="btn btn-primary"[^>]*data-webapp-action="connect-device"/
      );
      // A place is left: both, the second one quiet.
      const some = own(view, { ...connect, ...bought });
      expect(has(some, "open-device-topup")).toBe(1);
      expect(some).toMatch(/class="btn btn-outline"[^>]*data-webapp-action="open-device-topup"/);
      expect(words(some)).toContain(locale.wa_devices_connect);
      expect(words(some)).toMatch(/Купить|Buy/);
      // No place left: more places, and nothing to connect to.
      const reached = own(view, { ...connect, ...full, ...bought });
      expect(has(reached, "connect-device")).toBe(0);
      expect(reached).toMatch(/class="btn btn-primary"[^>]*data-webapp-action="open-device-topup"/);
      expect(reached).not.toContain(hint);
      // None to buy: one line on what to do.
      expect(own(view, { ...connect, ...full })).toContain(hint);
    }
  );

  it("a trial at its limit has one line and the way to a tariff", () => {
    const trial = {
      ...full,
      subscription: { active: true, device_topup_unavailable_reason: "trial_subscription" },
    };
    const html = own("line", trial);
    expect(html).toContain(locale.wa_devices_trial_limit);
    expect(html).toContain('data-webapp-action="open-trial-tariff-purchase"');
    expect(html).not.toContain(hint);
    expect(html).not.toContain(locale.wa_device_topup_unavailable_trial_subscription);
    // The core's card says it as before.
    expect(screen({}, trial)).toContain(locale.wa_device_topup_unavailable_trial_subscription);
  });

  it("the way to connect a device is there once: in the list where the list has a place", () => {
    const count = (list: string, params = {}) =>
      screen({ variant: { summary: "number", list }, params: { list: params } }, connect).match(
        /data-webapp-action="connect-device"/g
      )?.length;
    for (const list of ["cards", "list", "shelf", "focus"]) expect(count(list), list).toBe(1);
    expect(count("shelf", { free: "none" })).toBe(1);
  });

  it("offers to disconnect the device unused for long only with no place left", () => {
    const ago = (days: number) => new Date(Date.now() - days * 86_400_000).toISOString();
    const devices = [
      { ...device, last_connected_at: ago(0) },
      { ...device, index: 2, token: "tv", display_name: "TV", last_connected_at: ago(26) },
    ];
    const at = (max: number, list: string, days = 26) =>
      screen(
        { variant: { list } },
        {
          devicesData: {
            current_devices: 2,
            max_devices: max,
            devices: [devices[0], { ...devices[1], last_connected_at: ago(days) }],
          },
        }
      );
    for (const list of ["list", "focus"]) {
      expect(at(2, list)).toContain(locale.wa_devices_idle);
      expect(at(3, list)).not.toContain(locale.wa_devices_idle);
      expect(at(2, list, 3)).not.toContain(locale.wa_devices_idle);
    }
    expect(at(2, "shelf")).not.toContain(locale.wa_devices_idle);
  });

  it("a view of another version is the core's own", () => {
    const old = screen({ variant: { summary: "segments", list: "activity" } });
    expect(old).toContain("devices-summary-card");
    expect(old).toContain("device-card");
  });

  const full = { devicesData: { current_devices: 1, max_devices: 1, devices: [device] } };
  const hint = locale.wa_devices_status_reached_hint;

  it.each(["badge", "dot", "none"])(
    "says what to do at the limit when the status is a %s and there is no button",
    (form) => {
      const status = { params: { summary: { status: { form } } } };
      expect(screen(status, full)).toContain(hint);
      const canBuy = { ...full, subscription: { active: true, can_topup_devices: true } };
      expect(screen(status, canBuy)).not.toContain(hint);
      expect(screen({ ...status, hidden: ["topup"] }, canBuy)).toContain(hint);
      expect(screen(status)).not.toContain(hint);
    }
  );

  it("offers more places at the limit only where the theme shows a way to them", () => {
    const canBuy = { ...full, subscription: { active: true, can_topup_devices: true } };
    const strip = { params: { summary: { status: { form: "strip" } } } };
    for (const devices of [{}, strip]) {
      expect(screen(devices, canBuy)).toContain(locale.wa_devices_progress_reached_topup);
      const hidden = screen({ ...devices, hidden: ["topup"] }, canBuy);
      expect(hidden).toContain(locale.wa_devices_progress_reached);
      expect(hidden).not.toContain(locale.wa_devices_progress_reached_topup);
    }
  });

  it("leaves the hint to the core's sentence, and adds it to a text of the theme", () => {
    expect(screen({ params: { summary: { status: { form: "strip" } } } }, full)).not.toContain(
      hint
    );
    const own = { form: "strip", states: { reached: { text: "Full: {used}/{limit}" } } };
    const html = screen({ params: { summary: { status: own } } }, full);
    expect(html).toContain("Full: 1/1");
    expect(html).toContain(hint);
  });

  it("the free place connects a device only when there is a way to", () => {
    const shelf = { variant: { list: "shelf" } };
    expect(screen(shelf)).not.toContain('data-webapp-action="connect-device"');
    expect(screen(shelf)).toContain("data-free-place");
    expect(screen(shelf, { openConnect: () => {} })).toContain(
      'data-webapp-action="connect-device"'
    );
  });
});
