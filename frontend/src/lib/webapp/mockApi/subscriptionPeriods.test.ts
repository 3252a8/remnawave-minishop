import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { DEV_MOCK } from "../previewMock";
import type { SubscriptionDaysQuote } from "../subscriptionDays";
import { buildAdminDemoFixtures } from "./adminFixtures";
import { subscriptionDaysDemoResponse } from "./subscriptionDays";

describe("subscription periods in the demo", () => {
  const fixtures = buildAdminDemoFixtures();
  const original = DEV_MOCK.data;
  const location = { search: "" };
  let webappFallbackResponse: typeof import("./webappFallback").webappFallbackResponse;

  beforeEach(async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2032-02-26T23:30:00Z"));
    location.search = "";
    vi.stubGlobal("window", { location });
    vi.stubGlobal("sessionStorage", { getItem: () => null, setItem: vi.fn() });
    ({ webappFallbackResponse } = await import("./webappFallback"));
    DEV_MOCK.data = structuredClone(original);
  });
  afterEach(() => {
    DEV_MOCK.data = original;
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  const ask = (path: string, body?: object) =>
    webappFallbackResponse(
      path,
      path,
      body ? { method: "POST", body: JSON.stringify(body) } : {},
      { currentLang: "en" },
      fixtures
    );

  it("keeps the subscription expired but the three-day grace period open", () => {
    location.search = "?grace_demo=1";
    expect(ask("/me")).toMatchObject({
      subscription: {
        active: false,
        days_left: 0,
        end_date_text: "25.02.2032",
        grace_until: "2032-02-28T23:30:00.000Z",
      },
    });
    location.search = "?grace_demo=expired";
    expect(ask("/me")).toMatchObject({ subscription: { grace_until: null } });
  });

  it("uses the trial's five days for both the activation response and the profile", () => {
    DEV_MOCK.data.settings.trial_requires_oauth = false;
    expect(ask("/trial/activate", {})).toMatchObject({ days: 5, end_date_text: "02.03.2032" });
    expect(DEV_MOCK.data.subscription).toMatchObject({
      end_date: "2032-03-02T23:30:00.000Z",
      end_date_text: "02.03.2032",
      days_left: 5,
      remaining_text: "5 days",
    });
    expect(ask("/promo/apply", { code: "DEMO" })).toMatchObject({ end_date_text: "09.03.2032" });
  });

  it("uses the offered period and keeps the same date through upgrade confirmation", () => {
    DEV_MOCK.data.referral.welcome_bonus_days = 3;
    expect(ask("/referral/welcome-bonus/claim", {})).toMatchObject({ end_date_text: "29.02.2032" });
    expect(DEV_MOCK.data.subscription.end_date).toBe("2032-02-29T23:30:00.000Z");
    const preview = ask("/promo/apply", { code: "UPGRADE" }) as {
      end_date: string;
      message: string;
    };
    expect(Date.parse(preview.end_date)).toBeGreaterThan(Date.now());
    const applied = ask("/promo/apply", { code: "UPGRADE", confirmed_target: "premium" }) as {
      end_date: string;
      end_date_text: string;
    };
    expect(applied.end_date).toBe(preview.end_date);
    expect(preview.message).toContain(applied.end_date_text);
  });

  it("debits and restores the quoted end date once, including the extra devices", () => {
    location.search = "?subscription_days=eligible";
    const options = () =>
      subscriptionDaysDemoResponse("/devices/topup-options", {}) as {
        plans: { device_count: number; subscription_days: SubscriptionDaysQuote }[];
        extra_hwid_devices_valid_until_text: string;
      };
    const { device_count, subscription_days: quote } = options().plans[0];
    const initial = DEV_MOCK.data.subscription;
    expect(Date.parse(String(quote.current_expires_at))).toBeGreaterThan(Date.now());
    expect(initial.end_date).toBe(quote.current_expires_at);
    const body = {
      method: "subscription_days",
      sale_mode: "hwid_devices",
      device_count,
      quote_token: quote.quote_token,
    };
    vi.advanceTimersByTime(2000);
    const result = subscriptionDaysDemoResponse("/payments", {
      method: "POST",
      body: JSON.stringify(body),
    }) as { payment_id: number };
    const paid = DEV_MOCK.data.subscription;
    expect(paid.end_date).toBe(quote.next_expires_at);
    expect(paid.days_left).toBe(Number(initial.days_left) - 4);
    expect(options().extra_hwid_devices_valid_until_text).toBe(paid.end_date_text);
    for (let attempt = 0; attempt < 2; attempt++)
      subscriptionDaysDemoResponse(`/admin/payments/${result.payment_id}/reverse`, {
        method: "POST",
        body: "{}",
      });
    expect(DEV_MOCK.data.subscription).toMatchObject({
      end_date: initial.end_date,
      end_date_text: initial.end_date_text,
      days_left: initial.days_left,
      extra_hwid_devices_valid_until_text: initial.end_date_text,
    });
    expect(options().extra_hwid_devices_valid_until_text).toBe(initial.end_date_text);
  });
});
