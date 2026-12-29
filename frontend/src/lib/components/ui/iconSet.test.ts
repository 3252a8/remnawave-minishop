import { describe, expect, it } from "vitest";
import { ICON_NAMES, findIcons, iconByName } from "./iconSet";

describe("the shop's icons", () => {
  it("are found by a part of the name, in any case", () => {
    expect(findIcons(" creditc ")).toContain("CreditCard");
    expect(findIcons("no such icon")).toEqual([]);
    expect(findIcons("")).toBe(ICON_NAMES);
  });

  it("draws a known name only", () => {
    expect(iconByName("CreditCard")).toBeTruthy();
    expect(iconByName(" CreditCard ")).toBe(iconByName("CreditCard"));
    for (const name of ICON_NAMES) expect(typeof iconByName(name)).toBe("function");
    for (const name of ["", null, "NoSuchIcon", "provider-logo", "toString"])
      expect(iconByName(name)).toBeNull();
  });
});
