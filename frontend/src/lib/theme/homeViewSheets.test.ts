import postcss, { type Rule } from "postcss";
import { describe, expect, it } from "vitest";
import {
  HOME_VIEWS,
  homeViewAttribute,
  homeViewSheet,
} from "../../../scripts/home-view-sheets.mjs";
import { lookSheetLayer, lookSheetNames } from "../../../scripts/look-sheets.mjs";
import { HOME_VIEW_STYLE_SHEETS, THEME_LOOK_STYLE_SHEETS, THEME_SHELL_SETTINGS } from "./looks";

/** Rules a selector of their own applies to: not frames of an animation, not nested ones. */
function ownRules(css: string): Rule[] {
  const rules: Rule[] = [];
  postcss.parse(css).walkRules((rule) => {
    for (let parent = rule.parent; parent && parent.type !== "root"; parent = parent.parent) {
      if (parent.type === "rule") return;
      if (parent.type === "atrule" && /keyframes$/i.test((parent as postcss.AtRule).name)) return;
    }
    rules.push(rule);
  });
  return rules;
}

describe("style sheets of the home views", () => {
  it("are listed alike by the Mini App, the build and the tools", async () => {
    expect([...HOME_VIEWS]).toEqual([...HOME_VIEW_STYLE_SHEETS]);
    for (const view of HOME_VIEWS)
      expect(Object.keys(THEME_SHELL_SETTINGS.home_view.values)).toContain(view);
    expect((await lookSheetNames()).sort()).toEqual([...THEME_LOOK_STYLE_SHEETS].sort());
    expect(lookSheetLayer("home-plate")).toBe("core.looks");
    expect(lookSheetLayer("win95")).toBe("core.base");
  });

  // A rule without the attribute would reach every shop that loads the sheet's
  // neighbour, and one outside the view's root would reach the checkout window.
  it("put every rule under the view's attribute and inside the view", async () => {
    for (const view of HOME_VIEWS) {
      const css = await homeViewSheet(view);
      const rules = ownRules(css);
      expect(rules.length, view).toBeGreaterThan(20);
      // The home's own rules reach the card of the view as well.
      const inside = [
        ".home-sub-view, .home-sub-view *",
        ".home-sub-card, .home-sub-view, .home-sub-view *",
      ];
      const prefixes = inside.map((place) => `${homeViewAttribute(view)} :is(${place}):is(`);
      const stray = rules.flatMap((rule) =>
        rule.selectors.filter((selector) => !prefixes.some((prefix) => selector.startsWith(prefix)))
      );
      expect(stray, view).toEqual([]);
      // The window's own root and kinds are not there: only the view's root.
      expect(css, view).not.toMatch(/\.checkout(?![\w-])|\.co-window|\.dialog-card/);
    }
  });

  it("take the parts' styles from the checkout window's own files, where they draw them", async () => {
    expect(await homeViewSheet("stage")).toContain(".co-stage-light");
    expect(await homeViewSheet("poster")).toContain(".co-scene-art");
    // The root's values of the window are the hero's: --co-gap and the others.
    expect(await homeViewSheet("stage")).toMatch(/\.home-hero-frame[^{]*\{[^}]*--co-gap/);
    // A view that draws itself takes nothing of the windows.
    expect(await homeViewSheet("ring")).not.toContain(".co-");
  });
});

describe("names of the home views' sheets", () => {
  it("are the views' names after home-", () => {
    expect(THEME_LOOK_STYLE_SHEETS.filter((name) => name.startsWith("home-"))).toEqual(
      HOME_VIEW_STYLE_SHEETS.map((view) => "home-" + view)
    );
  });
});
