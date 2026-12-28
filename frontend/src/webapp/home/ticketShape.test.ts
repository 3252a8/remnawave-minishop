import { describe, expect, it } from "vitest";
import { dropShadows, ticketPath } from "./ticketShape";

const box = { width: 300, height: 120, radius: [12, 12, 12, 12] as const };

describe("the outline of the ticket", () => {
  it("has a notch at both ends of a tear down the card", () => {
    const path = ticketPath({ ...box, radius: [12, 12, 12, 12], tear: 200, axis: "x" });
    expect(path).toContain("H191A9 9 0 0 0 209 0");
    expect(path).toContain("H209A9 9 0 0 0 191 120");
    // Four corners turn one way, the two notches the other.
    expect(path.match(/A12 12 0 0 1/g)).toHaveLength(4);
    expect(path.match(/A9 9 0 0 0/g)).toHaveLength(2);
    expect(path).toMatch(/^M12 0.*Z$/);
  });

  it("has them at the sides when the stub is below", () => {
    const path = ticketPath({ ...box, radius: [0, 0, 0, 0], tear: 80, axis: "y" });
    expect(path).toContain("V71A9 9 0 0 0 300 89");
    expect(path).toContain("V89A9 9 0 0 0 0 71");
    // Corners without a rounding are plain corners.
    expect(path).not.toContain("0 0 1");
  });
});

describe("the shadow of a cut card", () => {
  it("takes the outer shadows of the card, not those inside it", () => {
    expect(
      dropShadows(
        "rgba(255, 255, 255, 0.3) 0px 1px 0px 0px inset, rgba(0, 0, 0, 0.45) 0px 12px 32px -8px"
      )
    ).toBe("drop-shadow(0px 12px 32px rgba(0, 0, 0, 0.45))");
    expect(dropShadows("rgb(0, 0, 0) 4px 4px 0px 0px, rgb(9, 9, 9) 1px 2px 3px 0px")).toBe(
      "drop-shadow(4px 4px 0px rgb(0, 0, 0)) drop-shadow(1px 2px 3px rgb(9, 9, 9))"
    );
    expect(dropShadows("none")).toBe("");
  });
});
