import { describe, expect, it } from "vitest";
import type { ThemeBuilder } from "$lib/theme/builder";
import {
  compactStandsAlone,
  copyCompactHome,
  hiddenByCompact,
  SAID_BY_COMPACT,
  withSubscriptionView,
} from "./themeCompactHome";
import { homeBlocksOf, toggledBlock, withDesktop } from "./themeHomeEditor";

const empty: ThemeBuilder = { schema_version: 1, theme_api: 2 };
const shown = (builder: ThemeBuilder, list: "phone" | "desktop" = "phone") =>
  homeBlocksOf(builder, list)
    .filter((block) => !block.hidden && SAID_BY_COMPACT.includes(block.type as never))
    .map((block) => block.type);
const view = (builder: ThemeBuilder) =>
  homeBlocksOf(builder).find((block) => block.type === "subscription")?.variant;

describe("the choice of the compact card", () => {
  it("hides what the card says itself and gives it back with another view", () => {
    const hidden = hiddenByCompact();
    const before = shown(empty);
    expect(before).toContain("traffic");
    const compact = withSubscriptionView(empty, "compact", "card", hidden);
    expect([view(compact), shown(compact)]).toEqual(["compact", []]);
    expect(compactStandsAlone(compact, "compact")).toBe(true);
    const ring = withSubscriptionView(compact, "ring", "compact", hidden);
    expect([view(ring), shown(ring)]).toEqual(["ring", before]);
    // After «undo» the compact card is there again: what it hid is still known.
    expect(shown(withSubscriptionView(compact, "line", "compact", hidden))).toEqual(before);
  });

  it("leaves alone what the owner hid before or showed since", () => {
    const hidden = hiddenByCompact();
    const own = toggledBlock(empty, "traffic");
    const compact = withSubscriptionView(own, "compact", "card", hidden);
    expect(shown(withSubscriptionView(compact, "ring", "compact", hidden))).not.toContain(
      "traffic"
    );
    const eye = toggledBlock(compact, "premium_traffic");
    expect(shown(eye)).toEqual(["premium_traffic"]);
    expect(compactStandsAlone(eye, "compact")).toBe(false);
    // A block the owner hid by the eye afterwards is the owner's too.
    hidden.phone.delete("premium_traffic");
    const again = toggledBlock(eye, "premium_traffic");
    expect(shown(withSubscriptionView(again, "ring", "compact", hidden))).toEqual([]);
  });

  it("does the same in a computer's own list", () => {
    const hidden = hiddenByCompact();
    const both = withDesktop(empty, true);
    const compact = withSubscriptionView(both, "compact", "card", hidden);
    expect(shown(compact, "desktop")).toEqual([]);
    expect(shown(withSubscriptionView(compact, "ring", "compact", hidden), "desktop")).toEqual(
      shown(both, "desktop")
    );
    // The list turned on later begins with the phone's hidden blocks.
    const phone = withSubscriptionView(empty, "compact", "card", hidden);
    copyCompactHome(hidden);
    const later = withDesktop(phone, true);
    expect(shown(withSubscriptionView(later, "ring", "compact", hidden), "desktop")).toEqual(
      shown(empty)
    );
  });
});
