import { describe, expect, it } from "vitest";
import type { ThemeBuilder } from "$lib/theme/builder";
import { sectionDiffers } from "./themeSection";
import { compiledBuilderFields } from "$lib/theme/builderCompile";
import {
  alignOf,
  buttonsLayoutOf,
  changedBlock,
  hasDesktop,
  homeBlocksOf,
  homeButtonsOf,
  movedBlock,
  movedButton,
  toggledBlock,
  toggledButton,
  withAlign,
  withButtonsLayout,
  withDesktop,
  withHomeBlocks,
} from "./themeHomeEditor";
import { withBlockWidth } from "./themeBlockWidths";

const empty: ThemeBuilder = { schema_version: 1, theme_api: 2 };
const widen = (
  builder: ThemeBuilder,
  type: string,
  width: 6 | 4 | 3 | 2,
  list: "phone" | "desktop" = "phone"
) =>
  withHomeBlocks(builder, list, (blocks) =>
    withBlockWidth(blocks, type, { device: "desktop", width }, { list })
  );
const types = (builder: ThemeBuilder, list: "phone" | "desktop" = "phone") =>
  homeBlocksOf(builder, list).map((block) => block.type);

describe("the theme editor's «Home»", () => {
  it("shows every block and the view of the subscription set without them", () => {
    const older = {
      ...empty,
      screens: { cabinet: { home: { subscription: { view: "stage" } } } },
    } as ThemeBuilder;
    const blocks = homeBlocksOf(older);
    expect(blocks.find((block) => block.type === "subscription")?.variant).toBe("stage");
    expect(blocks.find((block) => block.type === "devices")?.hidden).toBe(true);
    expect(homeBlocksOf(empty).find((block) => block.type === "subscription")?.variant).toBe(
      "card"
    );
  });

  it("moves, hides, sets the view and the width, and compiles them", () => {
    let next = movedBlock(empty, types(empty).indexOf("actions"), 0);
    expect(types(next)[0]).toBe("actions");
    next = toggledBlock(next, "devices");
    next = changedBlock(next, "devices", { variant: "slots" });
    next = widen(next, "devices", 3);
    next = widen(next, "traffic", 3);
    next = widen(next, "traffic", 6);
    // The buttons are never hidden.
    expect(toggledBlock(next, "actions")).toBe(next);
    const home = compiledBuilderFields(next).layout?.home as Record<string, unknown>;
    expect((home.order as string[])[0]).toBe("actions");
    expect(home.width).toEqual({ devices: 3 });
    expect(home.variant).toEqual({ devices: "slots" });
    expect(home.hidden).toEqual(["sections", "hero", "balance"]);
    // No view was chosen: the base's stays.
    expect(compiledBuilderFields(next).looks.home_view).toBeUndefined();
  });

  it("shows the hero as the glass figure when it is first shown", () => {
    const next = toggledBlock(empty, "hero");
    expect(homeBlocksOf(next).find((block) => block.type === "hero")).toEqual({
      type: "hero",
      variant: "glass",
    });
  });

  it("gives a computer its own list from the phone's", () => {
    const phone = widen(empty, "banners", 2);
    const next = withDesktop(phone, true);
    expect(hasDesktop(next)).toBe(true);
    expect(types(next, "desktop")).toEqual(types(next));
    // Two columns: the side blocks are half a row, the banners keep the phone's own.
    const desktop = homeBlocksOf(next, "desktop");
    expect(desktop.find((block) => block.type === "traffic")?.width).toBe(3);
    expect(desktop.find((block) => block.type === "banners")?.width).toBe(2);
    expect(desktop.find((block) => block.type === "actions")?.width).toBeUndefined();
    const wide = widen(next, "subscription", 4, "desktop");
    expect(
      homeBlocksOf(wide, "desktop").find((block) => block.type === "subscription")?.width
    ).toBe(4);
    expect(
      homeBlocksOf(wide).find((block) => block.type === "subscription")?.width
    ).toBeUndefined();
    expect(hasDesktop(withDesktop(wide, false))).toBe(false);
  });

  it("orders and hides the buttons and sets their layout", () => {
    let next = toggledButton(empty, "support");
    next = movedButton(
      next,
      homeButtonsOf(next).findIndex((b) => b.type === "support"),
      0
    );
    next = withButtonsLayout(next, "pair");
    expect(buttonsLayoutOf(next)).toBe("pair");
    expect(homeButtonsOf(next)[0]).toEqual({ type: "support" });
    expect(buttonsLayoutOf(withButtonsLayout(next, "stack"))).toBe("stack");
    // A button moved and moved back leaves nothing in the draft.
    expect(movedButton(movedButton(empty, 0, 1), 1, 0)).toEqual(empty);
    expect(toggledButton(toggledButton(empty, "pay"), "pay")).toEqual(empty);
    const home = compiledBuilderFields(next).layout?.home as Record<string, unknown>;
    expect(home.buttons).toEqual({
      layout: "pair",
      order: ["support", "install", "pay", "change_tariff", "topup", "topup_premium"],
      hidden: ["change_tariff"],
    });
  });

  it("leaves nothing behind when a change is taken back", () => {
    const hidden = toggledBlock(empty, "server_status");
    expect(hidden.screens?.cabinet?.home?.blocks).toBeDefined();
    expect(toggledBlock(hidden, "server_status").screens?.cabinet?.home?.blocks).toBeUndefined();
  });

  it("keeps a view chosen by name, the card too, through every other change", () => {
    let next = changedBlock(empty, "subscription", { variant: "card" });
    const view = () => compiledBuilderFields(next).looks.home_view;
    expect(view()).toBe("card");
    next = toggledBlock(toggledBlock(next, "server_status"), "server_status");
    expect(view()).toBe("card");
    next = movedBlock(movedBlock(next, 3, 5), 5, 3);
    expect(view()).toBe("card");
    // No difference from a base that draws the card, one from a base that does not.
    expect(sectionDiffers(next, "home")).toBe(false);
    expect(sectionDiffers(next, "home", { home_view: "compact" })).toBe(true);
    const compact = changedBlock(next, "subscription", { variant: "compact" });
    expect(sectionDiffers(compact, "home")).toBe(true);
    expect(sectionDiffers(compact, "home", { home_view: "compact" })).toBe(false);
    // Another block of the list hidden is a difference whatever the view.
    expect(sectionDiffers(toggledBlock(next, "offers"), "home")).toBe(true);
    const older = { ...empty, screens: { cabinet: { home: { subscription: { view: "card" } } } } };
    expect(sectionDiffers(older as ThemeBuilder, "home")).toBe(false);
  });

  it("writes the place only when it differs from the core's", () => {
    expect(alignOf(empty)).toBe("end");
    expect(alignOf(withAlign(empty, "center"))).toBe("center");
    expect(withAlign(empty, "end").screens).toBeUndefined();
  });

  it("shows the view of the base and does not write it as a choice", () => {
    const subscription = (builder: ThemeBuilder) =>
      homeBlocksOf(builder).find((block) => block.type === "subscription");
    expect(subscription(empty)?.variant).toBe("card");
    const next = toggledBlock(empty, "offers");
    expect(compiledBuilderFields(next).looks.home_view).toBeUndefined();
    const based = homeBlocksOf(next, "phone", "compact");
    expect(based.find((block) => block.type === "subscription")?.variant).toBe("compact");
    // A view of its own wins.
    const own = changedBlock(next, "subscription", { variant: "ring" });
    expect(compiledBuilderFields(own).looks.home_view).toBe("ring");
  });
});
