import { describe, expect, it } from "vitest";

import { columnsFor } from "./segmentColumns";

describe("the columns of a row of choices", () => {
  it("keeps one row while it fits", () => {
    expect(columnsFor([60, 60, 60], 200)).toBe(0);
  });

  it("splits five evenly, never one alone on the last row", () => {
    // Four would fit in a row, but 4 + 1 leaves one alone: 3 + 2.
    expect(columnsFor([90, 90, 90, 90, 90], 400)).toBe(3);
    // Three do not fit: 2 + 2 + 1 is no better, one per row.
    expect(columnsFor([150, 150, 150, 150, 150], 320)).toBe(1);
  });

  it("puts at most so many to a row, though more would fit", () => {
    expect(columnsFor([40, 60, 50, 65, 60], 320, 3)).toBe(3);
    expect(columnsFor([40, 60, 50], 320, 3)).toBe(0);
  });

  it("splits six as 3 + 3 or 2 + 2 + 2, seven as 4 + 3", () => {
    expect(columnsFor([90, 90, 90, 90, 90, 90], 380)).toBe(3);
    expect(columnsFor([90, 90, 90, 90, 90, 90], 250)).toBe(2);
    expect(columnsFor(Array(7).fill(80), 340)).toBe(4);
  });
});
