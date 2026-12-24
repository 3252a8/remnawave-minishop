import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

import { builtinCheckoutLayout } from "$lib/checkout/builtins";
import type { CheckoutLayout } from "$lib/checkout/layout";
import {
  DRAFT_MODELS,
  DraftError,
  WHOLE_LAYOUT_FIELDS,
  draftErrorPath,
  readCheckoutDraft,
} from "./checkoutLayoutDraft";

/** The showcase as plain data: the edits below put into it what its type would refuse. */
type Fields = Record<string, unknown>;
type PlainLayout = Fields & {
  blocks: unknown[];
  window: Fields;
  typography: Fields;
  tariffs: Fields;
  scenarios: Fields & { gift: Fields & { blocks: Fields[] } };
};
type Edit = (layout: PlainLayout) => unknown;

function draft(edit: Edit): PlainLayout {
  const layout = JSON.parse(JSON.stringify(builtinCheckoutLayout("showcase"))) as PlainLayout;
  edit(layout);
  return layout;
}

function refusedAt(layout: unknown): string {
  try {
    readCheckoutDraft({ layout });
  } catch (error) {
    if (error instanceof DraftError) return draftErrorPath(error);
    throw error;
  }
  return "";
}

const onBlock =
  (index: number, values: object): Edit =>
  (layout) =>
    Object.assign(layout.blocks[index] as Fields, values);
const onGift =
  (values: object): Edit =>
  (layout) =>
    Object.assign(layout.scenarios.gift, values);

// Paths answered by the admin routes of the backend for the same drafts. A block's
// view and its list of facts are checked about the block as a whole, so theirs stop
// at its index; unknown keys come after every known field.
const REFUSED: [string, Edit][] = [
  ["layout.blocks.1.current", onBlock(1, { current: "big" })],
  ["layout.blocks.1.figures", onBlock(1, { figures: "maybe" })],
  ["layout.blocks.1.figures", onBlock(1, { figures: 2 })],
  ["layout.blocks.1.ribbon", onBlock(1, { ribbon: [] })],
  ["layout.blocks.1.image_overflow", onBlock(1, { image_overflow: {} })],
  ["layout.blocks.4.result", onBlock(4, { result: "maybe" })],
  ["layout.blocks.4.expanded", onBlock(4, { expanded: "" })],
  ["layout.blocks.3.badge", onBlock(3, { badge: 121 })],
  ["layout.blocks.3.badge", onBlock(3, { badge: true })],
  ["layout.blocks.2.glow", onBlock(2, { glow: true })],
  ["layout.blocks.2", onBlock(2, { "a b": 1 })],
  ["layout.blocks.1.badge", onBlock(1, { result: "x", figures: "x", badge: "x" })],
  ["layout.blocks.1.ribbon", onBlock(1, { aaa: 1, ribbon: "x" })],
  ["layout.blocks.1", onBlock(1, { view: "slider" })],
  ["layout.blocks.1.view", onBlock(1, { view: 3 })],
  ["layout.blocks.1.glow", onBlock(1, { view: "slider", glow: 1 })],
  ["layout.blocks.1.show.1", onBlock(1, { show: ["image", "glow"] })],
  ["layout.blocks.1", onBlock(1, { show: ["image", "image"] })],
  ["layout.blocks.1.label.ru", onBlock(1, { label: { ru: "x".repeat(41) } })],
  ["layout.blocks.1.label", onBlock(1, { label: { "RU!": "x" } })],
  ["layout.blocks.10.type", (layout) => layout.blocks.push({ type: "banner" })],
  ["layout.blocks.10.type", (layout) => layout.blocks.push({ view: "bar" })],
  ["layout.blocks.10", (layout) => layout.blocks.push("x")],
  ["layout.blocks", (layout) => (layout.blocks = [])],
  ["layout.blocks", (layout) => layout.blocks.push(...Array(25).fill({ type: "text" }))],
  ["layout.backdrop", (layout) => (layout.backdrop = "glow")],
  ["layout.window.phone", (layout) => (layout.window.phone = "wide")],
  ["layout.window.desktop", (layout) => (layout.window.desktop = "huge")],
  [
    "layout.window.phone",
    (layout) => Object.assign(layout, { backdrop: "x", window: { phone: 1 } }),
  ],
  ["layout.scenarios.gift.window.phone", onGift({ window: { phone: "wide" } })],
  ["layout.scenarios.gift.window.tablet", onGift({ window: { tablet: "page" } })],
  ["layout.scenarios.gift.backdrop", onGift({ backdrop: "glow" })],
  ["layout.scenarios.gift.glow", onGift({ glow: 1 })],
  ["layout.scenarios.gift.hide.1", onGift({ hide: ["promo", "x"] })],
  [
    "layout.scenarios.gift.blocks.1.current",
    (layout) => (layout.scenarios.gift.blocks[1].current = "big"),
  ],
  ["layout.scenarios.trial", (layout) => (layout.scenarios.trial = {})],
  ["layout.scenarios.renewal", (layout) => (layout.scenarios.renewal = null)],
  ["layout.glow", (layout) => (layout.glow = 1)],
  ["layout.typography.price", (layout) => (layout.typography.price = "xxl")],
  ["layout.tariffs.pro.accent", (layout) => (layout.tariffs.pro = { accent: "#12345" })],
  ["layout.tariffs.pro.corner", (layout) => (layout.tariffs.pro = { corner: "abc" })],
  ["layout.tariffs", (layout) => (layout.tariffs["pro.max"] = { accent: "x" })],
  ["layout.based_on", (layout) => (layout.based_on = "NOPE!")],
];

describe("a checkout draft of the demo", () => {
  it.each(REFUSED)("is refused at %s as by the server", (path, edit) => {
    expect(refusedAt(draft(edit))).toBe(path);
  });

  it("is refused as a whole when it is no template", () => {
    expect([refusedAt("x"), refusedAt(null), refusedAt(undefined)]).toEqual(
      Array(3).fill("layout")
    );
  });

  it("comes back the way the server keeps it", () => {
    const read = readCheckoutDraft({
      layout: draft((layout) => {
        Object.assign(layout.blocks[1] as Fields, {
          figures: "Off",
          ribbon: 1,
          current: null,
          badge: 12,
        });
        layout.backdrop = null;
        layout.tariffs = { pro: { accent: "#AABBCC", label: { ru: " Хит " } } };
      }),
    });
    expect(read.blocks?.[1]).toMatchObject({ figures: false, ribbon: true, badge: 12 });
    expect("current" in read.blocks![1]).toBe(false);
    expect("backdrop" in read).toBe(false);
    expect(read.tariffs).toEqual({ pro: { accent: "#aabbcc", label: { ru: "Хит" } } });
    for (const key of ["classic", "steps", "compact", "showcase"]) {
      const layout = builtinCheckoutLayout(key) as CheckoutLayout;
      const { based_on: _basedOn, ...fields } = layout;
      expect(readCheckoutDraft({ layout })).toEqual(fields);
    }
  });

  it("knows exactly the fields of the server's contract", () => {
    const contract = JSON.parse(
      readFileSync(new URL("../../../../../docs/openapi.json", import.meta.url), "utf8")
    ).components.schemas as Record<string, { properties: object; required?: string[] }>;
    for (const [model, fields] of Object.entries(DRAFT_MODELS)) {
      expect([...fields].sort(), model).toEqual(Object.keys(contract[model].properties).sort());
    }
    // A template is whole when it writes down every field the server requires of one.
    expect([...WHOLE_LAYOUT_FIELDS].sort()).toEqual(
      contract.CheckoutLayout.required!.filter((name) => !/^(key|name|based_on)$/.test(name)).sort()
    );
  });
});
