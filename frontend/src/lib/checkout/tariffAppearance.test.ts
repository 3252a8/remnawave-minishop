import { describe, expect, it } from "vitest";

import { draftFromTariff, tariffFromDraft } from "$lib/admin/tariffDraft";
import { tariffAppearancesOf } from "$lib/admin/checkoutTariffLooks";
import { tariffPicture } from "../../webapp/checkout/checkoutPictures";
import { previewCheckoutPlans, shopTariffAppearance } from "./previewTariffs";
import { mergedTariffLook } from "./tariffAppearance.svelte";

describe("a tariff's own look", () => {
  it("is what the tariff keeps when the template says nothing", () => {
    expect(
      mergedTariffLook(
        { accent: "#112233", picture: "builtin:wave", figure: "crown", corner: "A" },
        undefined
      )
    ).toEqual({
      image: "builtin:wave",
      figure: "builtin:crown",
      accent: "#112233",
      corner: "A",
    });
  });

  it("gives way to the template field by field, the picture with the figure", () => {
    const look = mergedTariffLook(
      { accent: "#112233", picture: "builtin:wave", figure: "crown", label: { ru: "Хит" } },
      { image: "builtin:sun", corner: "K" }
    );
    expect(look).toEqual({
      image: "builtin:sun",
      accent: "#112233",
      label: { ru: "Хит" },
      corner: "K",
    });
  });

  it("puts its figure on a stage and its picture elsewhere", () => {
    const tariff = { key: "pro", image: "builtin:wave", figure: "builtin:crown" };
    expect(tariffPicture(tariff, ["pro"], true)).toBe("builtin:crown");
    expect(tariffPicture(tariff, ["pro"], false)).toBe("builtin:wave");
  });

  it("reaches the preview's plans and leaves out what is not set", () => {
    expect(
      shopTariffAppearance({ appearance: { accent: null, figure: "star", label: {} } })
    ).toEqual({ figure: "star" });
    expect(shopTariffAppearance({ appearance: null })).toBeNull();
  });

  it("survives the tariff editor", () => {
    const tariff = {
      key: "pro",
      billing_model: "period",
      appearance: { accent: "#aabbcc", picture: null, figure: "crown", label: null, corner: null },
    };
    const draft = draftFromTariff(tariff);
    expect(draft.appearance).toEqual({ accent: "#aabbcc", figure: "crown" });
    expect(tariffFromDraft(draft).appearance).toEqual({ accent: "#aabbcc", figure: "crown" });
    expect(tariffFromDraft({ ...draft, appearance: null })).not.toHaveProperty("appearance");
  });

  it("is moved from a template by the tariffs' current keys, its picture as the picture", () => {
    const moved = tariffAppearancesOf(
      {
        old: { image: "builtin:crown", accent: "#010203" },
        gone: { accent: "#ffffff" },
        empty: {},
      },
      [
        { key: "pro", legacyKeys: ["old"] },
        { key: "empty", legacyKeys: [] },
      ]
    );
    expect(moved).toEqual({ pro: { picture: "builtin:crown", accent: "#010203" } });
  });
});

describe("the preview's plans", () => {
  it("carry the tariff's look", () => {
    const plans = previewCheckoutPlans(
      {
        currency: "rub",
        tariffs: [
          {
            key: "pro",
            billing_model: "period",
            enabled: true,
            enabled_periods: [30],
            prices: { rub: { "30": 100 } },
            appearance: {
              accent: "#aabbcc",
              picture: null,
              figure: null,
              label: null,
              corner: null,
            },
          } as never,
        ],
      },
      "ru"
    );
    expect(plans[0]?.tariff_appearance).toEqual({ accent: "#aabbcc" });
  });
});
