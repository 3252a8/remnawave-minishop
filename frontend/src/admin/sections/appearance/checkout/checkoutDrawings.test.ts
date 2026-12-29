import { describe, expect, it } from "vitest";
import { CHECKOUT_BLOCK_VIEWS, type CheckoutBlockType } from "$lib/checkout/layout";
import { DRAWING_HEIGHT, DRAWING_WIDTH } from "../../../builder/drawing";
import { viewDrawing, windowDrawing, windowStyleDrawing } from "./checkoutDrawings";

const BLOCKS = Object.entries(CHECKOUT_BLOCK_VIEWS) as unknown as [CheckoutBlockType, string[]][];

describe("checkout drawings", () => {
  it.each(BLOCKS)("draws every view of %s in its own way", (type, views) => {
    const drawings = views
      .filter((view) => view !== "hidden")
      .map((view) => JSON.stringify(viewDrawing(type, view)));
    expect(drawings).not.toContain("[]");
    expect(new Set(drawings).size).toBe(drawings.length);
  });

  it("keeps the shapes inside the canvas, except a window cut off at the bottom", () => {
    for (const [type, views] of BLOCKS) {
      for (const [, x, y, width = 0, height = 0] of views.flatMap((view) =>
        viewDrawing(type, view)
      )) {
        expect(Math.min(x, y)).toBeGreaterThanOrEqual(0);
        expect(x + width).toBeLessThanOrEqual(DRAWING_WIDTH);
        if (type !== "header") expect(y + height).toBeLessThanOrEqual(DRAWING_HEIGHT);
      }
    }
  });

  it("lists packages instead of sliders on an add-on purchase", () => {
    const sliders = viewDrawing("addons", "sliders", "gift");
    expect(viewDrawing("addons", "sliders", "addon")).not.toEqual(sliders);
    expect(viewDrawing("addons", "stepper", "addon")).toEqual(viewDrawing("addons", "stepper"));
  });

  it("draws the window like the shop and in its own character", () => {
    const [theme, special] = ["theme", "special"].map(windowStyleDrawing);
    expect(theme.length).toBeGreaterThan(0);
    expect(special.length).toBeGreaterThan(0);
    expect(special).not.toEqual(theme);
    for (const [, x, y, width = 0, height = 0] of [...theme, ...special]) {
      expect(x + width).toBeLessThanOrEqual(DRAWING_WIDTH);
      expect(y + height).toBeLessThanOrEqual(DRAWING_HEIGHT);
    }
  });

  it("draws the two columns only on a desktop", () => {
    expect(windowDrawing("desktop", "wide").length).toBeGreaterThan(0);
    expect(windowDrawing("window", "wide")).toEqual([]);
  });
});
