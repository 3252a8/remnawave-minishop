import { describe, expect, it } from "vitest";
import { markPluginCards, pluginPart } from "./pluginParts";

/** An element as `markPluginCards` sees one. */
function element(
  classes: string,
  attributes: Record<string, string> = {},
  children: unknown[] = []
) {
  return {
    attributes,
    children,
    classList: { contains: (name: string) => classes.split(" ").includes(name) },
    hasAttribute: (name: string) => name in attributes,
    setAttribute: (name: string, value: string) => void (attributes[name] = value),
  };
}

describe("the blocks of plugins in the theme contract", () => {
  it("names a block by its plugin and view", () => {
    expect(pluginPart("bonus-wheel", "status-banner")).toBe("plugin.bonus-wheel.status-banner");
  });

  it("marks only a root drawn as the Core's card, and never over the plugin's own mark", () => {
    const card = element("card lbw-entry");
    const own = element("lbw-event-banner card-like");
    const marked = element("card", { "data-part-base": "plate" });
    const children = [card, own, marked];
    markPluginCards({ children } as unknown as Element);
    expect(card.attributes).toEqual({ "data-part-base": "card" });
    expect(own.attributes).toEqual({});
    expect(marked.attributes).toEqual({ "data-part-base": "plate" });
    // A root that only wraps one card gives the card; one of two may be anything.
    const inner = element("card");
    const [first, second] = [element("card"), element("card")];
    const wraps = [element("wrap", {}, [inner]), element("pair", {}, [first, second])];
    markPluginCards({ children: wraps } as unknown as Element);
    expect([inner, wraps[0], first].map((item) => item.attributes)).toEqual([
      { "data-part-base": "card" },
      {},
      {},
    ]);
  });
});
