import { describe, expect, it } from "vitest";
import type { ThemeBuilder } from "./builder";
import { compiledBuilderFields } from "./builderCompile";
import { changed, composedCells, editorButtons, filledRows, moved } from "./composition";
import { HOME_REGISTRY, translatedHome } from "./homeComposition";
import { defaultHomeOrder } from "../webapp/homeLayout";

const PICTURE = `/api/checkout-layouts/assets/${"a".repeat(64)}.webp`;
const draft = (home: Record<string, unknown>): ThemeBuilder =>
  ({ schema_version: 1, theme_api: 2, screens: { cabinet: { home } } }) as ThemeBuilder;

describe("the composition of the home screen", () => {
  it("compiles into the entry as the server does", () => {
    // backend: tests/contracts/test_home_composition_schema.py compiles the same settings.
    const fields = compiledBuilderFields(
      draft({
        blocks: [
          { type: "logo", variant: "left" },
          { type: "subscription", variant: "ticket", width: 4 },
          { type: "devices", variant: "slots", width: 2 },
          { type: "hero", variant: "own", params: { size: "s", picture: PICTURE } },
          { type: "offers", hidden: true },
          { type: "actions" },
        ],
        buttons: {
          layout: "pair",
          items: [{ type: "pay" }, { type: "install" }, { type: "support" }],
        },
        align: "center",
        spacing: { gap: 16, pad: 12, top: 40 },
        desktop: { blocks: [{ type: "traffic", variant: "ring", width: 3 }] },
      })
    );
    expect(fields.looks.home_view).toBe("ticket");
    expect(fields.layout?.home).toEqual({
      order: ["logo", "subscription", "devices", "hero", "offers", "actions"],
      hidden: ["offers"],
      width: { subscription: 4, devices: 2 },
      variant: { logo: "left", devices: "slots" },
      hero: { view: "own", size: "s", picture: PICTURE },
      buttons: { layout: "pair", order: ["pay", "install", "support"], hidden: [] },
      align: "center",
      spacing: { gap: 16, pad: 12, top: 40 },
      desktop: {
        order: ["traffic"],
        hidden: [],
        width: { traffic: 3 },
        variant: { traffic: "ring" },
        columns: 1,
      },
    });
  });

  it("fills the rows the theme gave to several blocks, not the block it left alone", () => {
    const filled = (width: Record<string, 6 | 4 | 3 | 2>) => {
      const order = Object.keys(width) as (typeof HOME_REGISTRY.blocks)[number][];
      return [
        ...filledRows(composedCells({ order, hidden: [], width, variant: {} }, HOME_REGISTRY)),
      ];
    };
    expect(filled({ banners: 3, trial: 3, balance: 6 })).toEqual(["banners", "trial"]);
    expect(filled({ banners: 2, trial: 2, balance: 2 })).toEqual(["banners", "trial", "balance"]);
    // Half and a third: no width takes the sixth left.
    expect(filled({ banners: 3, trial: 2, balance: 6 })).toEqual(["banners", "trial"]);
    expect(filled({ banners: 4, balance: 6 })).toEqual([]);
    // A third is still free for a block.
    expect(filled({ banners: 2, trial: 2, balance: 6 })).toEqual([]);
  });

  it("moves the view set without the blocks into its block on the first change", () => {
    const opened = translatedHome(draft({ subscription: { view: "plate", term: true } }));
    const home = opened.screens?.cabinet?.home;
    const blocks = home?.blocks || [];
    expect(blocks.find((block) => block.type === "subscription")?.variant).toBe("plate");
    expect(blocks.map((block) => block.type).sort()).toEqual([...HOME_REGISTRY.blocks].sort());
    expect(home?.subscription).toEqual({ term: true });
    expect(compiledBuilderFields(opened).looks.home_view).toBe("plate");
    // Without a view of its own the block names none: the base theme's stays.
    const plain = translatedHome(draft({}));
    expect(
      plain.screens?.cabinet?.home?.blocks?.find((block) => block.type === "subscription")
    ).toEqual({ type: "subscription" });
  });

  it("keeps the core's order of the screen: the editor lists the blocks in it", () => {
    expect(HOME_REGISTRY.coreOrder).toEqual([...defaultHomeOrder(false), "devices", "balance"]);
  });

  it("lists every button for the editor and changes them in place", () => {
    const buttons = editorButtons([{ type: "support" }], HOME_REGISTRY);
    expect(buttons).toEqual([
      { type: "support" },
      { type: "install" },
      { type: "pay" },
      { type: "change_tariff", hidden: true },
      { type: "topup" },
      { type: "topup_premium" },
    ]);
    expect(
      moved(buttons, 0, 2)
        .map((button) => button.type)
        .slice(0, 3)
    ).toEqual(["install", "pay", "support"]);
    expect(changed(buttons, "change_tariff", { hidden: false })[3]).toEqual({
      type: "change_tariff",
    });
  });
});
