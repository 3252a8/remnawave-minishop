import { describe, expect, it } from "vitest";
import en from "../../../../locales/en.json";
import ru from "../../../../locales/ru.json";
import { referralOffer, rewardParts, rewardSentence, welcomeText } from "./referralOffer";
import type { Translate } from "./types";

const words = (language: "ru" | "en") => {
  const messages = (language === "ru" ? ru : en) as Record<string, string>;
  const t: Translate = (key, params = {}) =>
    messages[key].replace(/\{(\w+)\}/g, (_, name: string) => String(params[name]));
  return { t, language };
};
const plain = (text: string) => text.replace(/[\u202f\u00a0]/g, " ");
const say = (parts: ReturnType<typeof rewardParts>, t: Translate) =>
  plain(rewardSentence(parts, t));

/** Two tariffs: the first gives least. */
const TARIFFS = [
  {
    title: "Standard",
    inviter_min_days: 14,
    inviter_max_days: 21,
    details: [
      { inviter_days: 14, friend_days: 7, inviter_balance_minor: 7500 },
      { inviter_days: 21, friend_days: 14, inviter_balance_minor: 15000 },
    ],
  },
  {
    title: "Premium",
    inviter_min_days: 31,
    inviter_max_days: 62,
    details: [
      { inviter_days: 31, friend_days: 21, inviter_balance_minor: 20000 },
      { inviter_days: 62, friend_days: 31, inviter_balance_minor: 30000 },
    ],
  },
];

describe("what a friend's purchase gives", () => {
  it("is told over every tariff, not by the first one", () => {
    const offer = referralOffer(TARIFFS);
    expect(offer.mine.days).toEqual({ min: 14, max: 62 });
    expect(offer.friend.days).toEqual({ min: 7, max: 31 });
    const { t, language } = words("ru");
    const [main] = rewardParts(offer.mine, "", { t, language });
    expect({ ...main, value: plain(main.value), text: plain(main.text) }).toEqual({
      upto: false,
      value: "14 – 62",
      unit: "дня подписки",
      text: "14 – 62 дня",
    });
  });

  it("is money when the customer chose the balance, and days where the shop set no sum", () => {
    const choice = { reward_choice: "balance", reward_currency: "RUB" };
    const { t, language } = words("ru");
    const all = rewardParts(referralOffer(TARIFFS, choice).mine, "RUB", { t, language });
    expect(all).toHaveLength(1);
    expect(plain(all[0].value)).toMatch(/^75 – 300\D+$/);
    expect(all[0].unit).toBe("на баланс");
    const mixed = [{ inviter_days: 10 }, { inviter_days: 30, inviter_balance_minor: 5000 }];
    const some = referralOffer(mixed, choice).mine;
    expect(some.money).toEqual({ min: 0, max: 5000 });
    expect(some.days).toEqual({ min: 0, max: 10 });
    expect(say(rewardParts(some, "RUB", { t, language }), t)).toMatch(/^до 50\D+ и до 10 дней$/);
    // Days are chosen: the sums are not promised.
    expect(referralOffer(TARIFFS, { ...choice, reward_choice: "days" }).mine.money).toBeNull();
  });

  it("«up to» stands where some terms give nothing, in the case the language asks for", () => {
    const offer = referralOffer([{ inviter_days: 0 }, { inviter_days: 21 }]);
    const [ruWords, enWords] = [words("ru"), words("en")];
    expect(say(rewardParts(offer.mine, "", ruWords), ruWords.t)).toBe("до 21 дня");
    expect(say(rewardParts(offer.mine, "", enWords), enWords.t)).toBe("up to 21 days");
    const two = referralOffer([{ inviter_days: 0 }, { inviter_days: 62 }]);
    expect(say(rewardParts(two.mine, "", ruWords), ruWords.t)).toBe("до 62 дней");
  });

  it("the friend's money and traffic stand with the days", () => {
    const offer = referralOffer(
      [
        {
          friend_days: 7,
          referee_balance_minor: 5000,
          traffic: { referee: { regular_gb: 50, premium_gb: 0 }, inviter: { regular_gb: 100 } },
        },
      ],
      { referee_reward_currency: "RUB" }
    );
    const { t, language } = words("ru");
    expect(say(rewardParts(offer.friend, "RUB", { t, language }), t)).toMatch(
      /^50\D+, 7 дней и 50 ГБ трафика$/
    );
    expect(say(rewardParts(offer.mine, "", { t, language }), t)).toBe("100 ГБ трафика");
  });

  it("says nothing for a shop without bonuses", () => {
    const { t, language } = words("ru");
    for (const details of [undefined, [], [{ inviter_days: 0, friend_days: 0 }]]) {
      const offer = referralOffer(details);
      expect(offer.mine).toEqual({ days: null, money: null, regular: null, premium: null });
      expect(rewardSentence(rewardParts(offer.mine, "", { t, language }), t)).toBe("");
    }
    expect(welcomeText({ days: 0, premiumGb: 0 }, { t, language })).toBe("");
    expect(welcomeText({ days: 3, premiumGb: 0 }, { t, language })).toBe("3 дня");
    expect(welcomeText({ days: 3, premiumGb: 0 }, { t, language }, true)).toBe("3 дня подписки");
    expect(welcomeText({ days: 0, premiumGb: 2 }, { t, language })).toBe("2 ГБ премиум-трафика");
  });
});
