import { describe, expect, it } from "vitest";
import { filledRows, type BlockWidth } from "./composition";
import { phoneCells, type PhoneWidth } from "./phoneWidths";

type Cell = [type: string, width: BlockWidth, phone?: PhoneWidth];
const drawn = (...cells: Cell[]) => {
  const list = cells.map(([type, width, phone_width]) => ({
    type,
    width,
    ...(phone_width ? { phone_width } : {}),
  }));
  return Object.fromEntries(
    [...phoneCells(list, filledRows(list))].map(([type, cell]) => [
      type,
      `${cell.width}${cell.fill ? " fill" : ""} → ${cell.drawn}`,
    ])
  );
};

describe("the width of a block on a phone", () => {
  it("is the core's without a choice of the theme: only the numbers stand by two", () => {
    // Beside a wide neighbour on a computer, alone in its row here: it fills the row.
    expect(drawn(["banners", 3], ["traffic", 3])).toEqual({
      banners: "6 fill → 6",
      traffic: "3 fill → 6",
    });
    expect(drawn(["traffic", 2], ["balance", 2])).toEqual({ traffic: "3 → 3", balance: "3 → 3" });
    // Alone on a computer too: it keeps the width it was given.
    expect(drawn(["traffic", 3])).toEqual({ traffic: "3 → 3" });
  });

  it("is the theme's where it has one, and half a row left alone stays half", () => {
    expect(drawn(["banners", 6, 3])).toEqual({ banners: "3 → 3" });
    expect(drawn(["traffic", 3, 6], ["balance", 3])).toEqual({
      traffic: "6 → 6",
      balance: "3 fill → 6",
    });
    // Two halves share the place of the one with nothing to show; the next row is its own.
    expect(drawn(["banners", 6, 3], ["trial", 6, 3], ["offers", 6, 3])).toEqual({
      banners: "3 fill → 3",
      trial: "3 fill → 3",
      offers: "3 → 3",
    });
  });
});
