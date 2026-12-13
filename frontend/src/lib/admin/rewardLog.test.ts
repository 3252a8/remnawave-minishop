import { describe, expect, it } from "vitest";

import en from "../../../../locales/en.json";
import ru from "../../../../locales/ru.json";
import { createI18n } from "../webapp/i18n";
import { journalContentText, rewardLogText, type LogReward } from "./rewardLog";

const NBSP = String.fromCharCode(160);
const GIB = 1024 ** 3;

function adminTranslate(language: "en" | "ru") {
  const { t } = createI18n({ messages: { ru, en }, defaultLang: language });
  return (key: string, params: Record<string, unknown> = {}, fallback = "") =>
    t(`admin_${key}`, params, fallback);
}

function reward(overrides: Partial<LogReward> = {}): LogReward {
  return {
    grant_id: 1,
    source: "referral_inviter",
    days: 0,
    regular_bytes: 0,
    premium_bytes: 0,
    permanent: false,
    amount_minor: 0,
    currency: "",
    ...overrides,
  };
}

// Compare with plain spaces, then check separately that units never wrap away from numbers.
const plain = (text: string) => text.replaceAll(NBSP, " ");

describe("rewardLogText", () => {
  const full = reward({
    days: 3,
    regular_bytes: 5 * GIB,
    premium_bytes: 2 * GIB,
    permanent: true,
    amount_minor: 15000,
    currency: "RUB",
  });

  it("words every part of a reward in Russian", () => {
    const text = rewardLogText(full, adminTranslate("ru"));
    expect(plain(text)).toBe(
      "#1 · За приглашение друга · 3 дня · постоянный трафик 5 ГБ · премиум-трафик 2 ГБ · 150.00 ₽"
    );
    for (const unit of ["3 дня", "5 ГБ", "2 ГБ", "150.00 ₽"]) {
      expect(text).toContain(unit.replace(" ", NBSP));
    }
  });

  it("words every part of a reward in English", () => {
    expect(plain(rewardLogText(full, adminTranslate("en")))).toBe(
      "#1 · Friend invited · 3 days · permanent traffic 5 GB · premium traffic 2 GB · 150.00 ₽"
    );
  });

  it.each([
    [1, "1 день"],
    [2, "2 дня"],
    [5, "5 дней"],
    [21, "21 день"],
  ])("pluralizes %s days", (days, text) => {
    expect(plain(rewardLogText(reward({ days }), adminTranslate("ru")))).toContain(text);
  });

  it("keeps a dot decimal for traffic and names the traffic mode once", () => {
    const ruText = adminTranslate("ru");
    const both = reward({ source: "survey", regular_bytes: 3.5 * GIB, premium_bytes: 1.25 * GIB });
    expect(plain(rewardLogText(both, ruText))).toBe(
      "#1 · За участие в опросе · переносимый трафик 3.5 ГБ · премиум-трафик 1.25 ГБ"
    );
    const premium = reward({ source: "referral_welcome", premium_bytes: GIB, permanent: true });
    expect(plain(rewardLogText(premium, ruText))).toBe(
      "#1 · Приветственный бонус · постоянный премиум-трафик 1 ГБ"
    );
    expect(plain(rewardLogText({ ...premium, permanent: false }, ruText))).toContain(
      "переносимый премиум-трафик 1 ГБ"
    );
  });

  it("names every source the core grants and keeps unknown sources readable", () => {
    const ruText = adminTranslate("ru");
    const enText = adminTranslate("en");
    for (const source of [
      "referral_inviter",
      "referral_referee",
      "referral_welcome",
      "login_method",
      "survey",
    ]) {
      for (const at of [ruText, enText]) {
        const [, label] = rewardLogText(reward({ source, days: 1 }), at).split(" · ");
        expect(label).not.toContain("_");
      }
    }
    expect(rewardLogText(reward({ source: "plugin_bonus", days: 1 }), ruText)).toContain(
      " · plugin_bonus · "
    );
  });

  it("prints money in the grant's own currency scale", () => {
    const text = rewardLogText(
      reward({ amount_minor: 250, currency: "USD" }),
      adminTranslate("en")
    );
    expect(plain(text)).toBe("#1 · Friend invited · 2.50 USD");
  });
});

describe("journalContentText", () => {
  it("falls back to the stored text for lines without reward terms", () => {
    const at = adminTranslate("ru");
    const stored = "#7 · referral_inviter · 3 days";
    expect(journalContentText({ content: stored, reward: null }, at)).toBe(stored);
    expect(journalContentText({ content: null }, at)).toBe("");
    expect(plain(journalContentText({ content: stored, reward: reward({ days: 3 }) }, at))).toBe(
      "#1 · За приглашение друга · 3 дня"
    );
  });
});
