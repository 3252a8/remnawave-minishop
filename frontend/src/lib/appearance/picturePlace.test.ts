import { describe, expect, it } from "vitest";
import { PICTURE_SIZE } from "$lib/theme/blockPicture";
import {
  bandShare,
  contrastOf,
  groundShare,
  picturePlace,
  quietField,
  type Box,
  type PlaceOptions,
  type Rgb,
} from "./picturePlace";

const box = (left: number, top: number, right: number, bottom: number): Box => ({
  left,
  top,
  right,
  bottom,
});
const figure: PlaceOptions = { side: "right", size: 128, kind: "figure" };
const band: PlaceOptions = { side: "right", size: 272, kind: "flat" };
const sizes = Array.from(
  { length: (PICTURE_SIZE.max - PICTURE_SIZE.min) / PICTURE_SIZE.step + 1 },
  (_, at) => PICTURE_SIZE.min + at * PICTURE_SIZE.step
);
/** A banner of one line, a half of a phone's row, a card and a row of a computer. */
const CARDS = [
  [370, 64],
  [179, 118],
  [368, 164],
  [1060, 76],
] as const;
const seen = (place: Box, width: number, height: number) =>
  (Math.min(place.right, width) - Math.max(place.left, 0)) *
  (Math.min(place.bottom, height) - Math.max(place.top, 0));

describe("the place of a picture on a card", () => {
  it("is on the side and of the size chosen, whatever the card holds", () => {
    for (const [width, height] of CARDS) {
      const full = [box(0, 0, width, height)];
      for (const size of sizes)
        for (const shape of [0.6, 1, 1.5]) {
          const right = picturePlace(width, height, { ...figure, size, shape }, full);
          const w = right.right - right.left;
          expect(Math.max(w, right.bottom - right.top)).toBeCloseTo(size);
          expect(w / (right.bottom - right.top)).toBeCloseTo(shape);
          const left = picturePlace(width, height, { ...figure, size, shape, side: "left" }, full);
          expect(left.left).toBeCloseTo(width - right.right);
          // Most of it is in the card, on its own side.
          expect(width - right.left).toBeGreaterThan(w * 0.8);
          expect(seen(right, width, height)).toBeGreaterThan(0);
        }
    }
  });

  it("shows more of the card's width taken with every step of the size", () => {
    for (const kind of ["figure", "flat"] as const)
      for (const [width, height] of CARDS) {
        const edges = sizes.map(
          (size) => picturePlace(width, height, { ...band, kind, size }, []).left
        );
        edges.slice(1).forEach((left, at) => expect(edges[at] - left).toBeGreaterThan(7));
      }
  });

  it("stands whole while it is small and goes behind the edge when it is large", () => {
    const small = picturePlace(370, 184, { ...figure, size: 64 }, []);
    expect(small).toMatchObject({ right: 358, bottom: 172 });
    const large = picturePlace(370, 184, { ...figure, size: 224 }, []);
    expect(large.right).toBeGreaterThan(370);
    expect(large.bottom).toBeGreaterThan(184);
  });

  it("stands where fewer words are, and in the middle of a low card", () => {
    const button = [box(14, 120, 356, 170)];
    expect(picturePlace(370, 184, { ...figure, size: 80 }, button).top).toBeLessThan(20);
    expect(picturePlace(370, 184, { ...figure, size: 80 }, []).bottom).toBeGreaterThan(160);
    const low = picturePlace(370, 60, { ...figure, size: 200 }, button);
    expect(low.top + low.bottom).toBeCloseTo(60);
  });

  it("melts a band from its side", () => {
    const place = picturePlace(560, 76, band, []);
    expect(place).toEqual(box(288, 0, 560, 76));
    expect(bandShare(560, place, "right")).toBe(1);
    expect(bandShare(300, place, "right")).toBeLessThan(0.02);
    expect(bandShare(5, picturePlace(560, 76, { ...band, side: "left" }, []), "left")).toBe(1);
  });
});

describe("a picture under words", () => {
  it("is quiet under a word in full and comes back round it", () => {
    const word = { ...box(41, 21, 99, 38), amount: 0.7 };
    const { cell, columns, values } = quietField(200, 120, [word]);
    const at = (x: number, y: number) =>
      values[Math.floor(y / cell) * columns + Math.floor(x / cell)];
    for (let x = 41; x < 99; x += 3) expect(at(x, 21)).toBeCloseTo(0.7);
    expect(at(99, 38)).toBeCloseTo(0.7);
    const right = [104, 112, 120, 128].map((x) => at(x, 30));
    right.slice(1).forEach((value, index) => expect(value).toBeLessThan(right[index]));
    expect(at(150, 30)).toBe(0);
  });

  it("takes as much of the ground as the words need for their contrast", () => {
    const [white, ink, muted]: Rgb[] = [
      [255, 255, 255],
      [15, 23, 42],
      [140, 150, 165],
    ];
    const [night, day]: Rgb[] = [
      [17, 24, 32],
      [255, 255, 255],
    ];
    const under = (picture: Rgb, ground: Rgb, share: number) =>
      picture.map((value, at) => value + (ground[at] - value) * share) as unknown as Rgb;
    for (const picture of [white, [240, 120, 220], [20, 200, 160], [0, 0, 0]] as Rgb[])
      for (const [word, ground] of [
        [white, night],
        [muted, night],
        [ink, day],
      ]) {
        const share = groundShare(word, picture, ground, 4.5);
        expect(contrastOf(word, under(picture, ground, share))).toBeGreaterThanOrEqual(4.49);
      }
    // A picture the words read on already is left as it is.
    expect(groundShare(white, [40, 10, 60], night, 4.5)).toBe(0);
    // Words that never read there keep nearly what they had.
    const faint: Rgb = [70, 80, 90];
    const share = groundShare(faint, white, night, 4.5);
    expect(contrastOf(faint, under(white, night, share))).toBeGreaterThan(
      contrastOf(faint, night) * 0.94
    );
  });
});
