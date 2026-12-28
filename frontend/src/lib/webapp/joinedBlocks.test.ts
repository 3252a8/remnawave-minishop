import { afterEach, describe, expect, it, vi } from "vitest";
import { joinedSides, surfacesOf } from "./joinedBlocks";

const box = (left: number, top: number, width: number, height: number) => ({
  left,
  top,
  right: left + width,
  bottom: top + height,
});

describe("the blocks without a gap", () => {
  it("join where they touch, not at the outside of the group", () => {
    expect(joinedSides([box(0, 0, 300, 50), box(0, 50, 300, 50), box(0, 100, 300, 50)])).toEqual([
      ["bottom"],
      ["top", "bottom"],
      ["top"],
    ]);
  });

  it("join side by side, within the rounding of their shares", () => {
    expect(joinedSides([box(0, 0, 149.98, 50), box(150, 0, 150, 50)])).toEqual([
      ["right"],
      ["left"],
    ]);
  });

  it("stay apart with a gap, or when they meet only at a corner", () => {
    expect(joinedSides([box(0, 0, 100, 50), box(0, 52, 100, 50)])).toEqual([[], []]);
    expect(joinedSides([box(0, 0, 100, 50), box(100, 50, 100, 50)])).toEqual([[], []]);
  });
});

describe("the surfaces of the blocks", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("are found where the browser has no checkVisibility(): Safari before 17.4", () => {
    class Element {
      children: Element[] = [];
      offsetHeight = 40;
      constructor(
        readonly name: string,
        readonly border: string,
        readonly drawn = true
      ) {}
      getClientRects() {
        return this.drawn ? [{}] : [];
      }
    }
    vi.stubGlobal("HTMLElement", Element);
    vi.stubGlobal("getComputedStyle", (node: Element) => ({
      position: "static",
      backgroundImage: "none",
      backgroundColor: "rgba(0, 0, 0, 0)",
      borderTopWidth: node.border,
    }));
    const root = new Element("root", "0px");
    const group = new Element("group", "0px");
    group.children = [new Element("card", "1px"), new Element("hidden", "1px", false)];
    root.children = [group];
    const found = surfacesOf(root as unknown as globalThis.Element);
    expect(found.map((node) => (node as unknown as Element).name)).toEqual(["card"]);
  });
});
