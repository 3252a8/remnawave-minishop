import { describe, expect, it } from "vitest";
import { homeCells, themeHomeLayout } from "$lib/webapp/homeLayout";
import { drawnPicture, readPicture } from "./blockPicture";
import { blocksLayout, composedCells, readArrangement } from "./composition";
import { HOME_REGISTRY } from "./homeComposition";

const UPLOADED = `/api/checkout-layouts/assets/${"a".repeat(64)}.webp`;

describe("the picture of a block", () => {
  it("is read leniently, as the server reads it", () => {
    expect(
      readPicture({ source: "builtin:shield", side: "behind", size: 999, strength: 40 })
    ).toEqual({ source: "builtin:shield", strength: 40 });
    expect(readPicture({ source: UPLOADED, side: "left" })).toEqual({
      source: UPLOADED,
      side: "left",
    });
    for (const source of ["builtin:ring", "builtin:unknown", "https://example.com/a.png", ""])
      expect(readPicture({ source })).toBeNull();
    expect(readPicture([])).toBeNull();
  });

  it("goes from a list to the arrangement and onto the cell, not onto a block without a card", () => {
    const picture = { source: "builtin:shield" };
    const layout = blocksLayout([{ type: "traffic", picture }, { type: "balance" }], []);
    expect(layout.picture).toEqual({ traffic: picture });
    const arrangement = readArrangement(
      { ...layout, picture: { traffic: picture, logo: picture, nothing: picture } },
      HOME_REGISTRY
    );
    expect(arrangement.picture).toEqual({ traffic: picture });
    const cells = composedCells(arrangement, HOME_REGISTRY);
    expect(cells.find((cell) => cell.type === "traffic")?.picture).toEqual(picture);
    expect(cells.find((cell) => cell.type === "balance")?.picture).toBeUndefined();
    expect(blocksLayout([{ type: "traffic" }], [])).not.toHaveProperty("picture");
    const drawn = homeCells(themeHomeLayout({ layout: { home: layout } }), {
      crowded: false,
      wide: false,
    });
    expect(drawn.find((cell) => cell.type === "traffic")?.picture).toEqual(picture);
  });

  it("takes the size and the strength of its kind", () => {
    expect(drawnPicture({ source: "builtin:shield" })).toMatchObject({
      kind: "figure",
      side: "right",
      size: 128,
      strength: 100,
    });
    expect(drawnPicture({ source: UPLOADED, size: 96 })).toMatchObject({
      kind: "flat",
      size: 96,
      strength: 70,
    });
  });
});
