import { devicesFact, endFacts, givenFacts } from "./homeFacts";
import { describe, expect, it } from "vitest";
import { homeCare } from "$lib/webapp/homeCare";
import { HomeView, type HomeViewInput } from "$lib/webapp/homeView.svelte";
import { DEFAULT_HOME_ELEMENT_VISIBILITY } from "$lib/webapp/themeStyle.js";
import type { BalanceView, SubscriptionView, Translate } from "$lib/webapp/types.js";
import { homeSays, scaleTicks, type HomeSays } from "./homeSays";

const HOUR = 3_600_000;
const DAY = 24 * HOUR;
const GB = 1024 ** 3;
const t = ((key: string, params?: Record<string, unknown>) =>
  params ? `${key}(${Object.values(params).join()})` : key) as Translate;

type Extra = Partial<HomeViewInput> & { beside?: string[]; devices?: Record<string, unknown> };

/** A subscription that ends in `ms`, or without a date. */
function customer(ms: number | null, fields: Record<string, unknown> = {}, extra: Extra = {}) {
  const { beside = [], devices, ...input } = extra;
  const now = Date.now();
  const end = ms === null ? null : new Date(now + ms);
  const subscription = {
    active: true,
    status: "ACTIVE",
    provider: "yookassa",
    end_date: end?.toISOString() ?? "",
    days_left: ms === null ? 0 : Math.max(0, Math.ceil(ms / DAY)),
    traffic_used_bytes: 62 * GB,
    traffic_limit_bytes: 150 * GB,
    max_devices: 5,
    ...fields,
  } as unknown as SubscriptionView;
  const home = new HomeView(() => ({
    appSettings: {},
    balance: { amount: 0, currency: "RUB" } as unknown as BalanceView,
    canChangeTariff: true,
    currentTariffName: "Standard",
    hasActiveTariffSubscription: true,
    hasMultipleTariffs: true,
    homeElementVisibility: DEFAULT_HOME_ELEMENT_VISIBILITY,
    premiumTrafficTopupUnlocked: false,
    referral: {},
    regularTrafficTopupBarClickable: false,
    regularTrafficTopupUnlocked: true,
    subscription,
    termUnitLabel: (value, unit) => (value === 1 ? unit : `${unit}s`),
    t,
    ...input,
  }));
  home.nowMs = now;
  const care = homeCare(home);
  const says: HomeSays = homeSays({
    home,
    care,
    balance: {} as BalanceView,
    currentTariffName: "Standard",
    devicesData: devices,
    beside: new Set(beside),
    tariffOrder: [],
    language: "en",
  });
  return { care, says, home };
}
const term = (ms: number | null, fields = {}) => {
  const said = customer(ms, fields).says.term;
  return said && `${said.value} ${said.word}`.trim();
};

describe("what is left of the term", () => {
  it("is told in years from a thousand days, in hours and minutes at the end", () => {
    expect(term(4006 * DAY)).toBe("11 years");
    expect(term(1000 * DAY)).toBe("2.5 years");
    expect(term(999 * DAY)).toBe("999 days");
    expect(term(23 * DAY)).toBe("23 days");
    expect(term(22 * HOUR)).toBe("22 hours");
    expect(term(HOUR)).toBe("1 hour");
    expect(term(40 * 60_000)).toBe("40 minutes");
    expect(term(null, { end_date_text: "01.01.2100", days_left: 27000 })).toBe("∞");
  });
});

describe("the state and its action", () => {
  const care = (ms: number | null, fields = {}, extra: Extra = {}) =>
    customer(ms, fields, extra).care;

  it("asks for what the customer has to do now, and for nothing otherwise", () => {
    expect(care(23 * DAY)).toMatchObject({ state: "calm", action: "change", main: false });
    expect(care(2 * DAY)).toMatchObject({ state: "expiring", action: "renew", main: true });
    expect(care(5 * DAY, { is_trial: true })).toMatchObject({ state: "trial", action: "choose" });
    expect(care(23 * DAY, { traffic_used_bytes: 150 * GB })).toMatchObject({
      state: "depleted",
      action: "topup",
      main: true,
    });
    expect(care(-2 * DAY, { active: false, status: "EXPIRED" })).toMatchObject({
      state: "ended",
      action: "renew",
      main: true,
    });
    expect(care(null, { active: false, status: "" })).toMatchObject({
      state: "none",
      action: "choose",
      main: true,
    });
  });

  it("stays calm when the renewal comes by itself or no traffic is sold", () => {
    const renews = { auto_renew_available: true, auto_renew_enabled: true };
    expect(care(2 * DAY, renews)).toMatchObject({ state: "calm", soon: false, main: false });
    expect(
      care(23 * DAY, { traffic_used_bytes: 150 * GB }, { regularTrafficTopupUnlocked: false })
    ).toMatchObject({ state: "depleted", action: "change", main: false });
  });
});

describe("what a view says", () => {
  it("does not repeat the blocks beside it, unless the owner asks", () => {
    const alone = customer(23 * DAY).says;
    expect(alone.traffic?.used).toBe("62");
    expect(alone.devices).toEqual({ taken: null, max: 5 });
    const beside = ["traffic", "devices"];
    const among = customer(23 * DAY, {}, { beside }).says;
    expect(among.traffic).toBeNull();
    expect(among.devices).toBeNull();
    const asked = { ...DEFAULT_HOME_ELEMENT_VISIBILITY, regularTraffic: "visible" as const };
    expect(
      customer(23 * DAY, {}, { beside, homeElementVisibility: asked }).says.traffic
    ).not.toBeNull();
    // A block with nothing to show says nothing: the view does.
    expect(customer(23 * DAY, { traffic_limit_bytes: 0 }, { beside }).says.unlimited).toBe(true);
  });

  it("knows who is connected only when the cabinet does", () => {
    const devices = { current_devices: 2, max_devices: 5 };
    expect(customer(23 * DAY, {}, { devices }).says.devices).toEqual({ taken: 2, max: 5 });
  });

  it("leaves out what the owner hides", () => {
    const hide = (part: string) =>
      customer(
        23 * DAY,
        {},
        {
          homeElementVisibility: { ...DEFAULT_HOME_ELEMENT_VISIBILITY, [part]: "hidden" },
        }
      ).says;
    expect(hide("subscriptionPeriod").term).toBeNull();
    expect(hide("subscriptionEnd")).toMatchObject({ end: "", date: null });
    expect(hide("regularTraffic").traffic).toBeNull();
    expect(hide("tariffName").name).toBe("wa_home_subscription_active");
  });

  it("knows the share of the paid period, and no share without one", () => {
    expect(customer(11 * DAY, { last_paid_duration_days: 30 }).says.left).toBeCloseTo(11 / 30);
    expect(customer(11 * DAY).says.left).toBeNull();
    // Days carried over from before are more than the period: nothing to measure by.
    expect(customer(45 * DAY, { last_paid_duration_days: 30 }).says.left).toBeNull();
  });
});

describe("the scale of the term", () => {
  const ticks = (ms: number, fields = {}) => scaleTicks(customer(ms, fields).says.span!);

  it("has a tick a day for a month, the days gone before today", () => {
    const month = ticks(23 * DAY, { last_paid_duration_days: 30 });
    expect(month).toHaveLength(31);
    expect(month.filter((tick) => tick.kind === "past")).toHaveLength(7);
    expect(month.filter((tick) => tick.kind === "now")).toHaveLength(1);
  });

  it("stays readable for hours and for years", () => {
    expect(ticks(22 * HOUR, { last_paid_duration_days: 30 })).toHaveLength(25);
    for (const days of [3, 60, 90, 180, 365, 1000, 4006]) {
      const count = ticks(days * DAY).length;
      expect(count, String(days)).toBeGreaterThan(4);
      expect(count, String(days)).toBeLessThanOrEqual(46);
    }
  });
});

describe("the facts of a card", () => {
  const facts = (days: number, fields = {}, data = {}, language = "ru") => {
    const { says, home } = customer(days * DAY, fields, data);
    return {
      end: endFacts(says),
      given: givenFacts(says, { home, language, beside: new Set() }),
      says,
      home,
    };
  };

  it("keeps the end apart from what the tariff gives, each with an icon of its own", () => {
    const { end, given } = facts(23);
    expect(end).toHaveLength(1);
    const icons = [...end, ...given].map(({ icon }) => icon);
    expect(given.length).toBeGreaterThan(1);
    expect(new Set(icons).size).toBe(icons.length);
  });

  it("says the limit of the devices as a number, not as an «up to»", () => {
    const said = (max: number, taken: number | null, language: string) =>
      devicesFact({ max, taken }, (key) => key, language).text;
    expect([1, 3, 5, 21].map((max) => said(max, null, "ru"))).toEqual(
      ["one", "few", "many", "one"].map((form) => `wa_co_devices_${form}`)
    );
    expect([1, 3].map((max) => said(max, null, "en"))).toEqual([
      "wa_co_devices_one",
      "wa_co_devices_many",
    ]);
    expect(said(5, 0, "ru")).toBe("wa_devices_count");
  });

  it("leaves the traffic to the bar where the view draws one", () => {
    const { says, home } = facts(23);
    const icons = (meter: boolean) =>
      givenFacts(says, { home, language: "ru", beside: new Set() }, { meter }).map(
        ({ icon }) => icon
      );
    expect(icons(true)).toEqual(icons(false).slice(1));
  });
});
