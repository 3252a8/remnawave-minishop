import { describe, expect, it } from "vitest";

import {
  bannerActionBody,
  bannerActionDraft,
  bannerActionProblem,
  bannerPromoErrorKey,
} from "./bannerAction";

describe("banner action", () => {
  it("round-trips the stored action and keeps hiding on by default", () => {
    expect(bannerActionDraft(null)).toEqual({ kind: "", promoCode: "", hideUnavailable: true });
    const draft = bannerActionDraft({ kind: "checkout_promo", promo_code: "START30" });
    expect(draft).toEqual({ kind: "checkout_promo", promoCode: "START30", hideUnavailable: true });
    expect(bannerActionBody({ ...draft, hideUnavailable: false })).toEqual({
      kind: "checkout_promo",
      promo_code: "START30",
      hide_unavailable: false,
    });
    expect(bannerActionBody({ ...draft, kind: "" })).toBeNull();
  });

  it("asks for a code and a label in every language that has a title", () => {
    const draft = bannerActionDraft({ kind: "checkout_promo", promo_code: "START30" });
    const texts = {
      ru: { title: "Скидка", button: "Применить" },
      en: { title: "", button: "" },
    };
    expect(bannerActionProblem(draft, texts)).toBe("");
    expect(bannerActionProblem({ ...draft, promoCode: " " }, texts)).toBe(
      "banners_action_code_required"
    );
    expect(bannerActionProblem(draft, { ...texts, en: { title: "Sale", button: " " } })).toBe(
      "banners_action_button_required"
    );
    expect(bannerActionProblem(bannerActionDraft(null), texts)).toBe("");
  });

  it("maps the server's code refusals to their messages", () => {
    expect(bannerPromoErrorKey("banner_promo_personal")).toBe("banners_code_personal");
    expect(bannerPromoErrorKey("banner_promo_not_checkout")).toBe("banners_code_not_checkout");
    expect(bannerPromoErrorKey("banner_changed")).toBe("");
  });
});
