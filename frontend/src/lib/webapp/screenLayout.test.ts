import { describe, expect, it } from "vitest";
import {
  BONUSES_REGISTRY,
  DEVICES_REGISTRY,
  SETTINGS_REGISTRY,
  SUPPORT_REGISTRY,
  lookInGeneral,
  screenCells,
  screenOrder,
  screenSpacingStyle,
  supportCells,
  themeScreenLayout,
} from "./screenLayout";

describe("the screens of the cabinet a theme arranges", () => {
  it("keeps the core's order without a layout", () => {
    expect(themeScreenLayout({})).toEqual({
      devices: null,
      bonuses: null,
      settings: null,
      support: null,
    });
    expect(screenOrder(null, BONUSES_REGISTRY)).toEqual(["gifts", "codes", "referrals"]);
    expect(screenOrder(null, SETTINGS_REGISTRY)).toEqual([
      "profile",
      "account",
      "codes",
      "general",
      "look",
      "menu",
    ]);
    expect(screenOrder(null, DEVICES_REGISTRY)).toEqual(["summary", "topup", "list"]);
    // The conversation comes only when a theme lists it; the help is a block as the rest.
    expect(screenOrder(null, SUPPORT_REGISTRY)).toEqual(["start", "help", "list"]);
  });

  it("shows the help of «Support» until the theme hides it, in the theme's order", () => {
    const types = (support: unknown, ticketsFirst = false, wide = false) =>
      supportCells(themeScreenLayout({ layout: { support } }).support, wide, ticketsFirst).map(
        (cell) => cell.type
      );
    expect(types({ order: ["start", "list"] })).toEqual(["start", "list", "help"]);
    expect(types({ order: ["help", "start", "list"] }, true)).toEqual(["help", "start", "list"]);
    expect(types({ hidden: ["help", "list"] })).toEqual(["start", "list"]);
    // No order of the theme's: the core's, with an open request over the help.
    const view = { variant: { list: "statuses" } };
    expect(types(view)).toEqual(["start", "help", "list"]);
    expect(types(view, true)).toEqual(["start", "list", "help"]);
    // A computer's own order is an order too.
    const desktop = { desktop: { order: ["help", "list", "start"] } };
    expect(types(desktop, true, true)).toEqual(["help", "list", "start"]);
  });

  it("puts the theme's order first and hides only what may be hidden", () => {
    const layout = themeScreenLayout({
      layout: {
        bonuses: { order: ["referrals", "nope", "referrals"], hidden: ["gifts"] },
        settings: { order: ["general", "profile"], hidden: ["profile", "general", "codes"] },
      },
    });
    // Nothing of «Bonuses» can be hidden: the activation codes stay there.
    expect(screenOrder(layout.bonuses, BONUSES_REGISTRY)).toEqual(["referrals", "gifts", "codes"]);
    expect(screenOrder(layout.settings, SETTINGS_REGISTRY)).toEqual([
      "general",
      "look",
      "account",
      "menu",
    ]);
  });

  it("reads widths, variants, a computer's own arrangement and the spacing", () => {
    const layout = themeScreenLayout({
      layout: {
        devices: {
          order: ["list", "summary"],
          width: { list: 4, summary: 2, nope: 3 },
          variant: { list: "shelf", summary: "plain" },
          desktop: { order: ["summary", "list"], width: { summary: 2, list: 4 } },
          align: "center",
          spacing: { gap: 20, pad: 99 },
        },
        settings: { order: ["account"], variant: { account: "panel", profile: "big" } },
      },
    });
    expect(layout.devices?.align).toBe("center");
    expect(layout.devices?.spacing).toEqual({ gap: 20 });
    // A view another version had is the core's own.
    expect(layout.settings?.variant).toEqual({ account: "panel" });
    // The button for more places stands right under the summary it was a part of.
    expect(screenCells(layout.devices, DEVICES_REGISTRY)).toEqual([
      { type: "list", variant: "shelf", width: 4, hidden: false },
      { type: "summary", variant: "bar", width: 2, hidden: false },
      { type: "topup", variant: "", width: 6, hidden: false },
    ]);
    expect(screenOrder(layout.devices, DEVICES_REGISTRY)).toEqual(["list", "summary", "topup"]);
    expect(screenCells(layout.devices, DEVICES_REGISTRY, true).map((cell) => cell.type)).toEqual([
      "summary",
      "topup",
      "list",
    ]);
    expect(screenSpacingStyle(layout.devices?.spacing)).toBe("--screen-gap:20px");
    expect(screenSpacingStyle({})).toBeUndefined();
  });

  it("hides the button for more places with the summary it followed", () => {
    const layout = themeScreenLayout({
      layout: { devices: { order: ["summary", "list"], hidden: ["summary"] } },
    });
    expect(screenOrder(layout.devices, DEVICES_REGISTRY)).toEqual(["list"]);
  });

  it("keeps the language and the mode in the general card until a theme takes them apart", () => {
    const together = (settings: unknown) =>
      lookInGeneral(
        screenCells(themeScreenLayout({ layout: { settings } }).settings, SETTINGS_REGISTRY)
      );
    expect(lookInGeneral(screenCells(null, SETTINGS_REGISTRY))).toBe(true);
    expect(together({ order: ["menu", "general"] })).toBe(true);
    expect(together({ order: ["look", "general"] })).toBe(false);
    expect(together({ order: ["general", "menu", "look"] })).toBe(false);
    expect(together({ variant: { look: "scenes" } })).toBe(false);
    expect(together({ variant: { general: "foot" } })).toBe(false);
    expect(together({ width: { look: 3 } })).toBe(false);
    expect(together({ picture: { look: { source: "builtin:spark" } } })).toBe(false);
    // What the general card has of its own is theirs too.
    expect(together({ order: ["general", "menu"], width: { general: 3 } })).toBe(true);
    expect(together({ picture: { general: { source: "builtin:spark" } } })).toBe(true);
  });
});
