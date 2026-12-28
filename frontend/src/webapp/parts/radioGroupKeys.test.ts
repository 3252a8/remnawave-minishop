import { describe, expect, it } from "vitest";
import { radioKeyTarget } from "./radioGroupKeys.js";

describe("radioKeyTarget", () => {
  it("moves with the arrows and wraps around", () => {
    expect(radioKeyTarget("ArrowRight", 0, 4)).toBe(1);
    expect(radioKeyTarget("ArrowDown", 3, 4)).toBe(0);
    expect(radioKeyTarget("ArrowLeft", 0, 4)).toBe(3);
    expect(radioKeyTarget("ArrowUp", 2, 4)).toBe(1);
  });

  it("jumps to the ends and ignores other keys", () => {
    expect(radioKeyTarget("Home", 2, 4)).toBe(0);
    expect(radioKeyTarget("End", 1, 4)).toBe(3);
    expect(radioKeyTarget("Enter", 1, 4)).toBe(-1);
    expect(radioKeyTarget("ArrowRight", 0, 0)).toBe(-1);
  });
});
