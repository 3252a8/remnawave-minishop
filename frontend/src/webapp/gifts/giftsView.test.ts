import { describe, expect, it } from "vitest";
import ru from "../../../../locales/ru.json";
import type { GiftView } from "$lib/webapp/gifts.svelte.js";
import type { Translate } from "$lib/webapp/types.js";
import { giftFacts, giftState, giftTerm, orderedGifts } from "./giftsView";

const t: Translate = (key, params = {}) =>
  (ru as Record<string, string>)[key].replace(/\{(\w+)\}/g, (_, name: string) =>
    String(params[name])
  );
const plain = (text: string) => text.replace(/[\u202f\u00a0]/g, " ");
const gift = (status: string, own: Partial<GiftView> = {}) =>
  ({
    gift_id: 1,
    status,
    duration_days: 90,
    bonus_days: 0,
    devices: 5,
    regular_limit_gb: 250,
    regular_bonus_gb: 0,
    premium_limit_gb: 50,
    premium_bonus_gb: 0,
    premium_unlimited: false,
    activated_at: null,
    ...own,
  }) as GiftView;

describe("the gifts of a theme's views", () => {
  it("the one to send comes first, one taken back last, the rest as they were", () => {
    const [revoked, opened, later, ready] = [
      gift("revoked", { gift_id: 1 }),
      gift("activated", { gift_id: 2 }),
      gift("activated", { gift_id: 3 }),
      gift("ready", { gift_id: 4 }),
    ];
    const order = orderedGifts([revoked, opened, later, ready]).map(({ gift_id }) => gift_id);
    expect(order).toEqual([4, 2, 3, 1]);
  });

  it("says the term, what is inside and whether it was opened", () => {
    expect(plain(giftTerm(gift("ready", { bonus_days: 7 }), t, "ru"))).toBe("90 + 7 дней");
    expect(giftFacts(gift("ready"), t, "ru").map(({ text }) => plain(text))).toEqual([
      "5 устройств",
      "250 ГБ",
      "50 ГБ премиум",
    ]);
    const open = gift("ready", { devices: 0, regular_limit_gb: 0, premium_unlimited: true });
    expect(giftFacts(open, t, "ru").map(({ text }) => text)).toEqual([
      "Без лимита устройств",
      "Трафик без лимита",
      "Премиум без лимита",
    ]);
    const bonus = gift("ready", { devices: null, regular_bonus_gb: 10, premium_limit_gb: 0 });
    expect(giftFacts(bonus, t, "ru").map(({ text }) => plain(text))).toEqual(["250 + 10 ГБ"]);
    expect(giftState(gift("ready"), t, "ru")).toBe("Ещё не открыт");
    expect(giftState(gift("revoked"), t, "ru")).toBe("Недоступен");
    const opened = gift("activated", { activated_at: "2025-09-05T13:00:00Z" });
    expect(giftState(opened, t, "ru")).toMatch(/^Открыт 5 сентября 2025/);
  });
});
