import { describe, expect, it } from "vitest";

import { TELEGRAM_STARS_MINI_APP_REQUIRED } from "$lib/webapp/tariffs.js";
import type { PaymentMethod } from "$lib/webapp/types.js";
import { lockedForGood, methodsInReach } from "./methodTiles.js";

describe("the methods a window is laid out for", () => {
  it("are the same whether a minimum amount locks one of them or not", () => {
    const card = { id: "card" };
    const bank = { id: "bank", min_amount: 500, min_currency: "RUB" };
    const stars = {
      id: "stars",
      disabled: true,
      disabled_reason: TELEGRAM_STARS_MINI_APP_REQUIRED,
    };
    const ids = (methods: PaymentMethod[]) => methodsInReach(methods).map((method) => method.id);
    expect(ids([card, bank, stars])).toEqual(["card", "bank"]);
    expect(ids([card, { ...bank, disabled: true }, stars])).toEqual(["card", "bank"]);
    expect(lockedForGood({ ...stars, disabled: false })).toBe(false);
  });
});
