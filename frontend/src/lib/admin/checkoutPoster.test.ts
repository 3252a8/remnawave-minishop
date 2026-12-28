import { describe, expect, it } from "vitest";
import { builtinCheckoutLayout } from "$lib/checkout/builtins";
import { CHECKOUT_SCENARIOS, type CheckoutBlock, type CheckoutLayout } from "$lib/checkout/layout";
import { resolveCheckoutScenario } from "$lib/checkout/resolve";
import {
  blockLook,
  cardFactChoices,
  hasLead,
  hasTiles,
  offersFigures,
  offersScale,
  offersSwitcher,
  pictureChoices,
} from "./checkoutLayoutEditorBlocks";
import { dropScreenStyle, openTemplate, resetTab, takeScreenFrom } from "./checkoutEdits";
import { orderContext, orderPlan } from "./checkoutOrder";
import {
  offersObjectMotion,
  changedTabs,
  errorPlace,
  hasLegacyScreenStyle,
  offersPriceSize,
  patchScreen,
  sameScreen,
} from "./checkoutScreens";

const builtin = (key: string): CheckoutLayout => builtinCheckoutLayout(key)!;

describe("the picture and the surface of a screen", () => {
  it("are kept on it only while they differ from purchase", () => {
    // Lines on one screen are a look of its own from schema 1: drawn, not edited.
    const lined = patchScreen(builtin("compact"), "gift", { surface: { edges: "lines" } });
    expect(lined.scenarios.gift).toEqual({ surface: { edges: "lines" } });
    expect(changedTabs(lined, "gift")).toMatchObject({ look: false, window: false });
    expect(hasLegacyScreenStyle(lined, "gift")).toBe(true);
    expect(resolveCheckoutScenario(lined, "gift", null).surface.edges).toBe("lines");
    expect(resolveCheckoutScenario(lined, "gift", null).surface.palette).toBe("theme");
    const back = patchScreen(lined, "gift", { surface: { edges: "cards" } });
    expect(back.scenarios.gift).toBeUndefined();
    expect(dropScreenStyle(openTemplate(lined), "gift").layout.scenarios.gift).toBeUndefined();
  });

  it("follow purchase where they were the same", () => {
    const before = patchScreen(builtin("compact"), "first_purchase", {
      backdrop: "picture",
      picture: "builtin:wave",
    });
    const after = patchScreen(before, "first_purchase", { picture: "builtin:fold" });
    expect(resolveCheckoutScenario(after, "gift").picture).toBe("builtin:fold");
  });

  it("count as a difference of the window only while a picture is drawn", () => {
    const poster = builtin("poster");
    expect(changedTabs(poster, "renewal").look).toBe(true);
    const plain = patchScreen(poster, "first_purchase", { backdrop: "none" });
    expect(changedTabs(plain, "renewal").window).toBe(false);
    const reset = resetTab(openTemplate(poster), "renewal", "look").layout;
    expect(resolveCheckoutScenario(reset, "renewal").picture).toBe("tariff");
  });

  it("come with a screen taken from another template", () => {
    const compact = openTemplate(builtin("compact"));
    const taken = takeScreenFrom(compact, "balance_topup", builtin("poster")).layout;
    expect(sameScreen(taken, "balance_topup", builtin("poster"))).toBe(true);
    // The poster's style stays the poster's: the screen takes the compact's own.
    expect(resolveCheckoutScenario(taken, "balance_topup", null).surface.palette).toBe("theme");
    expect(resolveCheckoutScenario(taken, "balance_topup").picture).toBe("builtin:sun");
    expect(resolveCheckoutScenario(taken, "gift").backdrop).toBe("none");
  });

  it("have a place in the editor for a refused value", () => {
    expect(errorPlace("scenarios.gift.picture")).toMatchObject({ step: "gift", tab: "look" });
    expect(errorPlace("special_style.palette")).toMatchObject({ step: "style", tab: null });
    expect(errorPlace("surface.edges")).toMatchObject({ step: "first_purchase", tab: "look" });
  });
});

describe("posters in the editor", () => {
  const poster: CheckoutBlock = {
    type: "tariffs",
    view: "poster",
    show: ["traffic"],
    current: "poster",
  };

  it("offer their words and big numbers, and no picture: it is the window's", () => {
    expect(cardFactChoices(poster, "first_purchase")).toEqual([
      "description",
      "traffic",
      "devices",
      "premium",
      "label",
      "corner",
    ]);
    expect(pictureChoices(poster, "first_purchase")).toEqual([]);
    expect(offersFigures(poster, "first_purchase")).toBe(true);
    // The renewed tariff says its name and dates: nothing there is a choice.
    // A tariff change says under the name which tariff is replaced, not its description.
    expect(cardFactChoices(poster, "tariff_change")).not.toContain("description");
    expect(cardFactChoices(poster, "renewal")).toEqual([]);
    expect(offersFigures(poster, "renewal")).toBe(false);
  });

  it("are seen even when the shop sells one tariff", () => {
    const shop = { tariffs: 1, periods: 3, description: true };
    const row = (key: string) => {
      const screen = resolveCheckoutScenario(builtin(key), "first_purchase");
      const plan = orderPlan(screen.blocks, orderContext(screen, shop));
      const rows = [...plan.zones.flatMap((zone) => zone.rows), ...plan.after];
      return rows.find((item) => item.block.type === "tariffs");
    };
    expect(row("poster")?.reason).toBeNull();
    expect(row("showcase")?.reason).toBe("one_tariff");
  });

  it("let the size of prices act on strips and on the split window", () => {
    for (const screen of ["tariff_change", "addon", "balance_topup"] as const) {
      const resolved = resolveCheckoutScenario(builtin("poster"), screen);
      const phone = { ...resolved, window: { phone: "page", desktop: "page" } as const };
      expect(offersPriceSize(resolved)).toBe(true);
      expect(offersPriceSize(phone)).toBe(true);
    }
  });
});

describe("plates, bars and small pictures in the editor", () => {
  const poster: CheckoutBlock = {
    type: "tariffs",
    view: "poster",
    show: ["traffic", "devices"],
    figures: true,
    current: "poster",
  };
  const packages: CheckoutBlock = { type: "addons", view: "strip", result: true };

  it("offers other ways to choose wherever posters are turned over on a plate", () => {
    expect(offersSwitcher(poster, "first_purchase", "plate")).toBe(true);
    expect(offersSwitcher(poster, "first_purchase", "print")).toBe(false);
    expect(offersSwitcher(poster, "renewal", "plate")).toBe(false);
    expect(offersSwitcher({ ...poster, view: "carousel" }, "first_purchase", "plate")).toBe(false);
  });

  it("offers bars only beside numbers on a plate", () => {
    expect(offersScale(poster, "first_purchase", "plate")).toBe(true);
    expect(offersScale(poster, "first_purchase", "print")).toBe(false);
    expect(offersScale({ ...poster, figures: false }, "first_purchase", "plate")).toBe(false);
    expect(offersScale({ ...poster, show: ["devices"] }, "first_purchase", "plate")).toBe(false);
    expect(offersScale(packages, "addon", "plate")).toBe(true);
    expect(offersScale({ ...packages, result: false }, "addon", "plate")).toBe(false);
    expect(offersScale({ ...packages, view: "cards" }, "addon", "plate")).toBe(false);
  });

  it("offers a plate and glass tiles only to screens that draw them", () => {
    const screens = (key: string) =>
      CHECKOUT_SCENARIOS.map((screen) => {
        const { blocks } = resolveCheckoutScenario(builtin(key), screen);
        return [hasLead(blocks, screen), hasTiles(blocks, screen)];
      });
    expect(screens("prism")).toEqual(CHECKOUT_SCENARIOS.map(() => [true, true]));
    expect(screens("showcase")).toEqual(CHECKOUT_SCENARIOS.map(() => [false, false]));
  });

  it("tell two looks apart", () => {
    const look = (block: CheckoutBlock) => blockLook(block, "first_purchase");
    expect(look({ ...poster, switcher: "names" })).not.toEqual(look(poster));
    expect(look({ ...poster, scale: false })).toEqual(look(poster));
  });
});

describe("the movement of an own picture on a stage", () => {
  const own = "/api/checkout-layouts/assets/" + "a".repeat(64) + ".webp";
  const offered = (change: Partial<CheckoutLayout>, screen = CHECKOUT_SCENARIOS[0]) =>
    offersObjectMotion(resolveCheckoutScenario({ ...builtin("prism"), ...change }, screen));

  it("is offered only while such a picture stands there", () => {
    expect(offered({})).toBe(false);
    expect(offered({ tariffs: { standard: { image: "builtin:crown" } } })).toBe(false);
    expect(offered({ tariffs: { standard: { image: own } } })).toBe(true);
    expect(offered({ picture: own })).toBe(true);
    expect(offered({ picture: own, backdrop: "picture" })).toBe(false);
  });

  it("is not offered where the tariffs have their pictures on the cards", () => {
    const blocks = builtin("prism").blocks.map((block) =>
      block.type === "tariffs" ? { ...block, view: "grid", show: ["image" as const] } : block
    );
    expect(offered({ blocks, tariffs: { standard: { image: own } } })).toBe(false);
  });
});
