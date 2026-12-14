import { describe, expect, it } from "vitest";
import { focusedBlock } from "./checkoutFocus";

const blocks = [
  { id: "a", type: "text" as const },
  { id: "b", type: "tariffs" as const },
  { id: "c", type: "text" as const },
];

describe("focusedBlock", () => {
  it("counts only the blocks of the same type", () => {
    expect(focusedBlock(blocks, { type: "tariffs", stamp: 1 })?.id).toBe("b");
    expect(focusedBlock(blocks, { type: "text", index: 1, stamp: 1 })?.id).toBe("c");
  });

  it("finds nothing without a focus or for a block the window does not draw", () => {
    expect(focusedBlock(blocks, null)).toBeUndefined();
    expect(focusedBlock(blocks, { type: "promo", stamp: 1 })).toBeUndefined();
    expect(focusedBlock(blocks, { type: "text", index: 2, stamp: 1 })).toBeUndefined();
  });
});
