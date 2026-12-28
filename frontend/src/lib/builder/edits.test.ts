import { describe, expect, it } from "vitest";
import { hasKeys, keyValue, resetKeys, setKey, takeKeys } from "./edits";

const draft = {
  key: "mine",
  style: { looks: { surface: "glass", button: "fill" }, density: "compact" },
};

describe("take and reset parts of a draft", () => {
  it("takes the parts another draft has, and drops what it leaves out", () => {
    const source = { style: { looks: { surface: "lines" } } };
    const next = takeKeys(draft, source, ["style.looks.surface", "style.looks.button"]);
    expect(next).toEqual({
      key: "mine",
      style: { looks: { surface: "lines" }, density: "compact" },
    });
    expect(draft.style.looks).toEqual({ surface: "glass", button: "fill" });
    expect(next.style.looks).not.toBe(source.style.looks);
  });

  it("resets parts to the base and removes what is left empty", () => {
    const next = resetKeys(draft, ["style.looks", "style.density"]);
    expect(next).toEqual({ key: "mine" });
    expect(hasKeys(draft, ["style.density"])).toBe(true);
    expect(hasKeys(next, ["style.density", "style.looks.surface"])).toBe(false);
    expect(resetKeys(draft, ["screens.cabinet"])).toEqual(draft);
  });

  it("sets one part and drops it again", () => {
    const next = setKey(draft, "screens.cabinet.nav.phone", "docked");
    expect(keyValue(next, "screens.cabinet.nav.phone")).toBe("docked");
    expect(setKey(next, "screens.cabinet.nav.phone", undefined)).toEqual(draft);
    expect(keyValue(draft, "style.looks.surface")).toBe("glass");
  });
});
