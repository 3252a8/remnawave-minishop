import { describe, expect, it } from "vitest";
import { uniqueKeys, withoutRepeats } from "./uniqueKeys.js";

describe("keys of server lists", () => {
  it("keeps the keys and numbers only the repeated ones", () => {
    expect(uniqueKeys(["a", "b", "a", "a"], String)).toEqual(["a", "b", "a#2", "a#3"]);
    // A real key that looks like a numbered one is not taken twice either.
    expect(uniqueKeys(["a", "a#2", "a"], String)).toEqual(["a", "a#2", "a#3"]);
    expect(uniqueKeys([{}, {}], () => undefined)).toEqual(["", "#2"]);
  });

  it("drops copies and keeps the first of them", () => {
    const items = [
      { id: 1, name: "first" },
      { id: 2, name: "second" },
      { id: 1, name: "copy" },
    ];
    expect(withoutRepeats(items, (item) => item.id)).toEqual(items.slice(0, 2));
    expect(withoutRepeats([300, 300, 500], Number)).toEqual([300, 500]);
  });
});
