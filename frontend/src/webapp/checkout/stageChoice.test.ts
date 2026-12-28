import { describe, expect, it } from "vitest";
import { NAME_TRACK, nameTrack } from "./nameTrack.js";
import { besideStyle, wordsStyle } from "../parts/posterMotion.js";
import { radioKeyTarget } from "../parts/radioGroupKeys.js";
import { boxOf, standingPlace } from "../parts/visibleBox.js";

describe("the row of names", () => {
  const widths = [100, 200, 100];

  it("has the chosen one in the middle and the others at equal distances from it", () => {
    const [first, chosen, last] = nameTrack(widths, 1);
    expect(chosen).toEqual({ x: 0, scale: 1, away: 0 });
    expect(first.x).toBeCloseTo(-(100 + NAME_TRACK.gap + (100 * NAME_TRACK.scale) / 2));
    expect(last.x).toBeCloseTo(-first.x);
    expect(first.scale).toBeCloseTo(NAME_TRACK.scale);
  });

  it("goes smoothly from one to the next and gives way a little at the ends", () => {
    const near = nameTrack(widths, 0.999)[1];
    expect(near.x).toBeCloseTo(0, 0);
    expect(nameTrack(widths, -0.1)[0].x).toBeCloseTo(10);
    expect(nameTrack(widths, 2.1)[2].x).toBeCloseTo(-10);
    expect(nameTrack([80], 0)).toEqual([{ x: 0, scale: 1, away: 0 }]);
    expect(nameTrack([], 0)).toEqual([]);
  });
});

describe("neighbours on a stage", () => {
  it("stand at the edges, and the ones after them are gone", () => {
    expect(besideStyle(0)).toContain("transform: none");
    expect(besideStyle(1)).toContain("translate3d(50.00%, 0, 0)");
    expect(besideStyle(-1)).toContain("translate3d(-50.00%, 0, 0)");
    expect(besideStyle(-1)).not.toContain("hidden");
    expect(besideStyle(2)).toContain("visibility: hidden");
  });

  it("turn words over one after the other", () => {
    for (const offset of [0.5, 0.7, 1]) {
      expect(wordsStyle(offset, "slide")).toContain("opacity: 0.000");
    }
    expect(wordsStyle(-0.25, "slide")).toContain("opacity: 0.500");
    expect(wordsStyle(0, "slide")).toContain("opacity: 1");
  });

  it("do not go round with the arrow keys", () => {
    expect(radioKeyTarget("ArrowRight", 2, 3, true)).toBe(2);
    expect(radioKeyTarget("ArrowLeft", 0, 3, true)).toBe(0);
    expect(radioKeyTarget("ArrowRight", 2, 3)).toBe(0);
  });
});

describe("an own picture", () => {
  const draw = (side: number, seen: (x: number, y: number) => boolean) =>
    Array.from({ length: side * side * 4 }, (_, at) =>
      at % 4 === 3 && seen(Math.floor(at / 4) % side, Math.floor(at / 4 / side)) ? 255 : 0
    );

  it("stands by its visible part", () => {
    const box = boxOf(
      draw(10, (x, y) => x >= 6 && y >= 2 && y < 8 && x + y > 8),
      10
    );
    expect(box).toEqual({ left: 0.6, top: 0.2, width: 0.4, height: 0.6, solid: false });
    const place = standingPlace({ ...box, ratio: 1 });
    expect(place.top + place.height * (box.top + box.height / 2)).toBeCloseTo(50);
    expect(place.left + place.width * (box.left + box.width / 2)).toBeCloseTo(50);
    expect(place.height * box.height).toBeCloseTo(100);
  });

  it("without a clear corner is a card, and an empty one takes its whole place", () => {
    expect(
      boxOf(
        draw(8, () => true),
        8
      )
    ).toMatchObject({ width: 1, height: 1, solid: true });
    expect(
      boxOf(
        draw(8, () => false),
        8
      )
    ).toMatchObject({ width: 1, height: 1, solid: false });
    const wide = standingPlace({ left: 0, top: 0, width: 1, height: 1, ratio: 2, solid: true });
    expect(wide).toEqual({ left: 0, top: 25, width: 100, height: 50 });
  });
});
