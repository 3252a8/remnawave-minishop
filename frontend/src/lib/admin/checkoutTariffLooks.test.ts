import { builtinCheckoutLayout, BUILTIN_CHECKOUT_LAYOUT_KEYS } from "$lib/checkout/builtins";
import { CHECKOUT_SCENARIOS, type CheckoutLayout, type TariffCardFact } from "$lib/checkout/layout";
import { automaticPicture } from "$lib/appearance/art/pictures";
import type { CheckoutPreviewPlan } from "$lib/checkout/previewTariffs";
import { describe, expect, it } from "vitest";

import {
  dropScreenStyle,
  editBlocks,
  editSettings,
  editShared,
  openTemplate,
  resetTab,
} from "./checkoutEdits";
import { setTariffAppearance } from "./checkoutLayoutEditor";
import { cardFacts, updateBlock } from "./checkoutLayoutEditorBlocks";
import { changedTabs, screenBlocks } from "./checkoutScreens";
import { automaticPictures, knownFacts, showNewFacts, tariffLooks } from "./checkoutTariffLooks";

const open = (key: string) => openTemplate({ ...builtinCheckoutLayout(key)!, key: "mine" });
const tariff = (key: string, legacyKeys: string[] = []) => ({ key, legacyKeys, name: key });
const SHOP = ["start", "plus", "max"];

describe("the look of tariffs", () => {
  it("shows the picture a template gives, and a letter where it gives none", () => {
    const looks = (key: string) =>
      tariffLooks(
        open(key).layout,
        SHOP.map((item) => tariff(item)),
        SHOP
      );
    const given = (stage: boolean) => SHOP.map((_, place) => automaticPicture(place, stage));
    expect(looks("poster").map((look) => look.picture)).toEqual(given(false));
    expect(looks("prism").map((look) => look.picture)).toEqual(given(true));
    for (const look of [...looks("poster"), ...looks("showcase")]) expect(look.chosen).toBe(false);
    for (const key of ["steps", "compact", "showcase"]) {
      expect(looks(key).map((look) => look.picture)).toEqual(["", "", ""]);
    }
  });

  it("gives a tariff out of the shop window the picture after the last", () => {
    const [hidden] = tariffLooks(open("poster").layout, [tariff("secret")], SHOP);
    expect(hidden.picture).toBe(automaticPicture(SHOP.length));
  });

  it("finds a look stored under a former key and says it was chosen", () => {
    const { layout } = open("poster");
    const stored = setTariffAppearance(layout, "old", { image: "/a.png", accent: "#112233" });
    expect(tariffLooks(stored, [tariff("plus", ["old"])], SHOP)[0]).toEqual({
      key: "plus",
      name: "plus",
      accent: "#112233",
      picture: "/a.png",
      chosen: true,
      missing: false,
      automatic: automaticPicture(1),
    });
  });

  it("goes by the screen first and by the rest of the template after it", () => {
    const base = open("showcase");
    expect(automaticPictures(base.layout)).toBeNull();
    const mixed = editSettings(base, "gift", { backdrop: "picture" });
    expect(automaticPictures(mixed.layout)).toBe("flat");
    const both = editSettings(mixed, "addon", { backdrop: "object" });
    expect(automaticPictures(both.layout, "addon")).toBe("glass");
    expect(automaticPictures(both.layout, "gift")).toBe("flat");
  });
});

describe("new pictures and words of tariffs", () => {
  const shows = (layout: CheckoutLayout, fact: "image" | "label" | "corner") =>
    CHECKOUT_SCENARIOS.flatMap((screen) =>
      screenBlocks(layout, screen)
        .filter((block) => block.type === "tariffs")
        .map((block) => cardFacts(block).includes(fact))
    );

  it("are seen at once on every screen of every template", () => {
    for (const key of BUILTIN_CHECKOUT_LAYOUT_KEYS.filter((name) => name !== "classic")) {
      for (const patch of [{ image: "builtin:wave" }, { label }, { corner: "1" }]) {
        const { layout } = showNewFacts(open(key), patch, []);
        const fact = Object.keys(patch)[0] as "image" | "label" | "corner";
        expect(shows(layout, fact), `${key} ${fact}`).not.toContain(false);
      }
    }
  });

  const label = { ru: "Best" };
  const sold = SHOP.map((item) => tariff(item));
  /** A template with a caption that only the gift, or no screen at all, shows. */
  const captioned = (shown: boolean) => {
    const before = open("showcase");
    const { tariffs } = setTariffAppearance(before.layout, "plus", { label });
    return CHECKOUT_SCENARIOS.reduce(
      (template, screen) => {
        const blocks = screenBlocks(template.layout, screen);
        const at = blocks.findIndex((block) => block.type === "tariffs");
        if (at < 0) return template;
        const show: TariffCardFact[] = cardFacts(blocks[at]).filter((fact) => fact !== "label");
        if (shown && screen === "gift") show.push("label");
        return editBlocks(template, screen, updateBlock(blocks, at, { show }));
      },
      editShared(before, { tariffs })
    );
  };

  it("leave alone what the owner has turned off on some screens", () => {
    const template = captioned(true);
    expect(shows(template.layout, "label")).toContain(false);
    expect(showNewFacts(template, { label }, sold)).toBe(template);
    // Taking a picture away or a colour asks for nothing.
    expect(showNewFacts(template, { image: undefined, accent: "#fff000" }, sold)).toBe(template);
    // A caption of a tariff that is not sold any more is not the first one.
    const { layout } = showNewFacts(template, { label }, [tariff("max")]);
    expect(shows(layout, "label")).not.toContain(false);
  });

  it("come back when no screen shows them: an older copy had no such choice", () => {
    const { layout } = showNewFacts(captioned(false), { label }, sold);
    expect(shows(layout, "label")).not.toContain(false);
  });

  it("offer a caption and a mark only when some tariff has them", () => {
    const { layout } = open("showcase");
    expect(knownFacts(layout, [], []).has("label")).toBe(false);
    expect(knownFacts(layout, [], []).has("premium")).toBe(true);
    const marked = setTariffAppearance(layout, "plus", { corner: "1", label: { en: "Best" } });
    expect(knownFacts(marked, [], []).has("label")).toBe(true);
    expect(knownFacts(marked, [], []).has("corner")).toBe(true);
    expect(knownFacts(marked, [tariff("max")], []).has("label")).toBe(false);
    const plan = { tariff_key: "plus", tariff_description: "", premium_monthly_gb: 5 };
    const facts = knownFacts(layout, [], [plan as CheckoutPreviewPlan]);
    expect([facts.has("description"), facts.has("premium")]).toEqual([false, true]);
  });
});

describe("what the window is made of", () => {
  it("differs and goes back to purchase with the rest of the look", () => {
    // The prism's renewal has a light of its own: first it repeats purchase.
    const before = resetTab(open("prism"), "renewal", "look");
    const edited = editSettings(before, "renewal", { surface: { lead: "print" } });
    expect(changedTabs(before.layout, "renewal").look).toBe(false);
    expect(changedTabs(edited.layout, "renewal").look).toBe(true);
    expect(resetTab(edited, "renewal", "look").layout).toEqual(before.layout);
    // Its tiles on one screen are a look of schema 1: dropped, not reset with a tab.
    const tiled = editSettings(before, "renewal", { surface: { tiles: "plain" } });
    expect(dropScreenStyle(tiled, "renewal").layout).toEqual(before.layout);
  });
});
