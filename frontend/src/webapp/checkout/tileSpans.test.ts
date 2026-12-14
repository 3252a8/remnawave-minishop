import { describe, expect, it } from "vitest";

import { TILE_TRACKS, tileSpans } from "./tileSpans.js";

describe("tiles of a choice", () => {
  it("stand three in a row and fill the last rows", () => {
    expect(tileSpans(0)).toEqual([]);
    expect(tileSpans(1)).toEqual([6]);
    expect(tileSpans(2)).toEqual([3, 3]);
    expect(tileSpans(3)).toEqual([2, 2, 2]);
    expect(tileSpans(4)).toEqual([3, 3, 3, 3]);
    expect(tileSpans(5)).toEqual([2, 2, 2, 3, 3]);
    expect(tileSpans(7)).toEqual([2, 2, 2, 3, 3, 3, 3]);
    expect(tileSpans(3, true)).toEqual([3, 3, 6]);
    for (let count = 1; count < 20; count += 1) {
      for (const twoInRow of [false, true]) {
        const tracks = tileSpans(count, twoInRow).reduce((sum, span) => sum + span, 0);
        expect(tracks % TILE_TRACKS).toBe(0);
      }
    }
  });
});
