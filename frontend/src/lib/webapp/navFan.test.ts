import { describe, expect, it } from "vitest";
import { FAN_ARC, fanPlaces } from "./navFan";

describe("the round button's fan", () => {
  it("lays the items on arcs where they do not touch", () => {
    for (const count of [1, 3, 4, 6, 9, 12]) {
      const places = fanPlaces(count);
      expect(places).toHaveLength(count);
      for (const [index, a] of places.entries())
        for (const b of places.slice(index + 1))
          expect(Math.hypot(a.x - b.x, a.y - b.y)).toBeGreaterThanOrEqual(50);
      // Every item is above or to the left of the button, never under it.
      for (const place of places) expect(Math.min(place.x, place.y)).toBeGreaterThanOrEqual(0);
    }
    expect(fanPlaces(FAN_ARC + 1)[FAN_ARC].x).toBeGreaterThan(fanPlaces(1)[0].x);
  });
});
