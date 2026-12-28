import { describe, expect, it } from "vitest";
import { sampledBlocks } from "./previewSamples";

const cells = [
  { type: "offers", width: 3 },
  { type: "traffic", width: 3 },
  { type: "trial", width: 6 },
] as const;

describe("the blocks the preview draws by an example", () => {
  it("are the one being set up and those of its row", () => {
    expect([...sampledBlocks(cells, "traffic", true)]).toEqual(["offers", "traffic"]);
    expect([...sampledBlocks(cells, "trial", true)]).toEqual(["trial"]);
    // A phone has rows of its own: the offers take the whole one there.
    expect([...sampledBlocks(cells, "offers", false)]).toEqual(["offers"]);
  });

  it("are none without an open row, or when the screen has no such block", () => {
    expect(sampledBlocks(cells, "", true).size).toBe(0);
    expect(sampledBlocks(cells, "summary", true).size).toBe(0);
  });
});
