import { describe, expect, it } from "vitest";
import { blocksLayout, composedCells, readArrangement } from "./composition";
import { HOME_REGISTRY } from "./homeComposition";
import { outlineStyle, readOutline } from "./blockOutline";
import { homeCells, themeHomeLayout } from "$lib/webapp/homeLayout";

describe("the outline of a block", () => {
  it("is read leniently, as the server reads it", () => {
    expect(readOutline({ color: "#00ff00", width: 9, halo: 2, tint: "yes" })).toEqual({
      color: "#00ff00",
      halo: 2,
    });
    expect(readOutline([])).toBeNull();
  });

  it("goes from a list to the arrangement and onto the cell, not onto a block without a card", () => {
    const layout = blocksLayout(
      [
        { type: "subscription", outline: {} },
        { type: "traffic" },
        { type: "plugin.wheel.entry", outline: { width: 4 } },
      ],
      []
    );
    expect(layout.outline).toEqual({ subscription: {}, "plugin.wheel.entry": { width: 4 } });
    const arrangement = readArrangement(
      { ...layout, outline: { ...(layout.outline as object), logo: {} } },
      HOME_REGISTRY
    );
    expect(arrangement.outline).toEqual({ subscription: {}, "plugin.wheel.entry": { width: 4 } });
    const cells = composedCells(arrangement, HOME_REGISTRY);
    expect(cells.find((cell) => cell.type === "subscription")?.outline).toEqual({});
    expect(cells.find((cell) => cell.type === "traffic")?.outline).toBeUndefined();
    expect(blocksLayout([{ type: "traffic" }], [])).not.toHaveProperty("outline");
    const home = themeHomeLayout({ layout: { home: layout } });
    const drawn = homeCells(home, { crowded: false, wide: false });
    expect(drawn.find((cell) => cell.type === "subscription")?.outline).toEqual({});
  });

  it("draws the accent, 2 px and a halo of 3 px by default", () => {
    expect(outlineStyle({})).toBe(
      "--block-outline:var(--accent);--block-outline-width:2px;--block-halo:3px"
    );
  });
});
