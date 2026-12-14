import { describe, expect, it } from "vitest";
import { scrollTopFor } from "./checkoutPreviewFocus";

describe("scrollTopFor", () => {
  const view = { top: 100, height: 400 };

  it("stays where it is while the whole block is in view", () => {
    expect(scrollTopFor({ top: 120, height: 200 }, view)).toBe(100);
    expect(scrollTopFor({ top: 106, height: 388 }, view)).toBe(100);
  });

  it("centres a block that is out of view or cut off", () => {
    expect(scrollTopFor({ top: 900, height: 100 }, view)).toBe(750);
    expect(scrollTopFor({ top: 450, height: 100 }, view)).toBe(300);
  });

  it("moves a block that touches the edge: its outline would be cut off", () => {
    expect(scrollTopFor({ top: 399, height: 100 }, view)).toBe(249);
  });

  it("shows a block taller than the window from its top", () => {
    expect(scrollTopFor({ top: 700, height: 390 }, view)).toBe(684);
  });

  it("never asks for less than the beginning", () => {
    expect(scrollTopFor({ top: 10, height: 50 }, view)).toBe(0);
  });
});
