import { describe, expect, it } from "vitest";
import type { SubscriptionView, UserProfile } from "$lib/webapp/types";
import {
  enabledChannels,
  loginAdvice,
  loginWays,
  notificationChannels,
  planFact,
} from "./settingsState";

const user = (own: Record<string, unknown> = {}) =>
  ({
    telegram_linked: true,
    telegram_id: 1,
    email: "a@b.c",
    external_identities: [],
    passkeys: [],
    ...own,
  }) as unknown as UserProfile;
const PROVIDERS = ["telegram", "email", "google", "passkey", "qr"];
const said = (ways: { id: string; linked: boolean }[]) =>
  ways.map(({ id, linked }) => (linked ? id : `+${id}`));

describe("the ways to sign in on «Settings»", () => {
  it("names what the shop offers and what is linked; a QR code is no way of its own", () => {
    expect(said(loginWays(user(), PROVIDERS, true))).toEqual([
      "telegram",
      "email",
      "+google",
      "+passkey",
    ]);
    const all = user({ external_identities: [{ provider: "google" }], passkeys: [{}] });
    expect(said(loginWays(all, PROVIDERS, true))).toEqual([
      "telegram",
      "email",
      "google",
      "passkey",
    ]);
  });

  it("leaves out the email and a service the shop has switched off", () => {
    const google = user({ external_identities: [{ provider: "google" }] });
    expect(said(loginWays(google, ["telegram", "email"], false))).toEqual(["telegram"]);
    // The Mini App opens in Telegram whatever the sign-in page offers.
    expect(said(loginWays(user(), ["email"], true))).toEqual(["telegram", "email"]);
    expect(said(loginWays(user({ telegram_linked: false }), ["email"], true))).toEqual(["email"]);
  });

  const advice = (own: Record<string, unknown>, providers = PROVIDERS, email = true) =>
    loginAdvice(loginWays(user(own), providers, email));
  it("advises the email only where the shop signs in by email", () => {
    expect(advice({ email: "" })).toEqual({ id: "email" });
    expect(advice({ email: "" }, ["telegram", "google"], false)).toEqual({ id: "another" });
    expect(advice({ email: "" }, ["telegram"], false)).toBeNull();
    expect(advice({ telegram_linked: false })).toEqual({ id: "telegram" });
    expect(advice({ telegram_linked: false }, ["email"])).toBeNull();
  });

  it("names the way that stays without Telegram", () => {
    expect(advice({})).toEqual({ id: "safe", way: "email" });
    expect(advice({ email: "", passkeys: [{}] })).toEqual({ id: "safe", way: "passkey" });
    expect(advice({ telegram_linked: false, passkeys: [{}] })).toBeNull();
  });
});

describe("the channels of the notifications", () => {
  it("counts an address letters go to, whoever signs in with it", () => {
    expect(notificationChannels(user(), true)).toEqual(["telegram", "email"]);
    expect(notificationChannels(user({ email: "" }), true)).toEqual(["telegram"]);
    const letters = user({ email: "", notification_email: "g@b.c" });
    expect(notificationChannels(letters, true)).toEqual(["telegram", "email"]);
    expect(notificationChannels(letters, false)).toEqual(["telegram"]);
    const preferences = {
      marketing_email: false,
      marketing_telegram: true,
      system_email: true,
      system_telegram: false,
    };
    expect(enabledChannels(preferences, ["telegram", "email"], "system")).toEqual(["email"]);
    expect(enabledChannels(preferences, ["email"], "marketing")).toEqual([]);
  });
});

describe("the plan on «Settings»", () => {
  const plan = (own: Record<string, unknown>) =>
    planFact({ active: true, end_date_text: "15.05.2037 10:00", ...own } as SubscriptionView, "ru");
  it("says the end, the renewal only where it may be on", () => {
    expect(plan({ auto_renew_enabled: true })).toEqual({
      state: "until",
      trial: false,
      day: "15\u00a0мая",
      year: "2037",
      date: "15\u00a0мая\u00a02037",
      renews: "on",
    });
    expect(plan({}).renews).toBe("");
    expect(plan({ auto_renew_available: true }).renews).toBe("off");
    expect(plan({ auto_renew_available: true, provider: "trial" })).toMatchObject({
      trial: true,
      renews: "",
    });
  });
  it("writes the date as the language does", () => {
    const end = { active: true, end_date_text: "15.05.2037" } as SubscriptionView;
    expect(planFact(end, "en")).toMatchObject({
      day: "May\u00a015",
      date: "May\u00a015,\u00a02037",
    });
  });
  it("tells no plan, one without an end and one whose end is not known apart", () => {
    expect(plan({ active: false }).state).toBe("none");
    expect(plan({ end_date_text: "31.12.2099 00:00" }).state).toBe("forever");
    expect(plan({ end_date_text: "N/A", end_date: "2099-12-31T00:00:00Z" }).state).toBe("forever");
    expect(plan({ end_date_text: "N/A" }).state).toBe("active");
    expect(plan({ end_date_text: "", end_date: "2027-01-02T00:00:00Z" }).day).toBe("2\u00a0января");
  });
});
