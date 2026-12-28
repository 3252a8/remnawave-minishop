import { describe, expect, it } from "vitest";
import { compiledBuilderFields } from "./builderCompile";
import { themeShellAttributes } from "./looks";
import { BUILDER_NAV_FORMATS } from "./builder";
import {
  NAV_DESKTOP_SETTINGS,
  NAV_PHONE_SETTINGS,
  navFormats,
  navItemKnown,
  navLabelsShown,
  navOrder,
  navPlaceOf,
  navSettingsShown,
  themeNavLayout,
} from "./nav";

const items = ["home", "invite", "devices", "support", "settings", "wheel:spin"].map((id) => ({
  id,
}));

describe("the menu of a theme", () => {
  it("compiles into shell attributes and an order, as the server does", () => {
    // backend: tests/contracts/test_theme_builder_schema.py, the same settings.
    const fields = compiledBuilderFields({
      schema_version: 1,
      theme_api: 2,
      screens: {
        cabinet: {
          nav: {
            phone: {
              format: "island",
              place: "top",
              position: "center",
              active: "pill",
              labels: "active",
              height: 60,
              icon: 22,
            },
            desktop: { format: "topbar" },
            items: [{ id: "devices" }, { id: "bonus-wheel:wheel" }, { id: "invite", hidden: true }],
          },
        },
      },
    });
    expect(fields.tokens).toEqual({ "--bottom-nav-height": "60px", "--nav-icon": "22px" });
    expect(themeShellAttributes({ looks: fields.looks })).toEqual({
      "data-nav": "island",
      "data-nav-place": "top",
      "data-nav-pos": "center",
      "data-nav-active": "pill",
      "data-nav-labels": "active",
      "data-nav-height": "own",
      "data-nav-icon": "own",
      "data-nav-desktop": "topbar",
    });
    expect(fields.layout?.nav).toEqual({
      order: ["devices", "bonus-wheel:wheel", "invite"],
      hidden: ["invite"],
    });
  });

  it("orders the items: the theme's first, new ones after, missing ones left out", () => {
    const layout = themeNavLayout({
      layout: { nav: { order: ["devices", "gone:page", "home"], hidden: ["support", "home"] } },
    });
    expect(layout).toEqual({ order: ["devices", "gone:page", "home"], hidden: ["support"] });
    expect(navOrder(layout, items).map((item) => item.id)).toEqual([
      "devices",
      "home",
      "invite",
      "settings",
      "wheel:spin",
    ]);
    expect(navOrder(null, items)).toEqual(items);
    expect(themeNavLayout({ layout: { nav: 3 } })).toBeNull();
  });

  it("knows the formats of a choice, and the core's own without one", () => {
    expect(navFormats({})).toEqual({ phone: "island", desktop: "column" });
    expect(navFormats({ nav: "bar" })).toEqual({ phone: "bar", desktop: "column" });
    // A format this core does not know: its own menu.
    expect(navFormats({ nav: "drawer" } as never)).toEqual({ phone: "island", desktop: "column" });
    expect(navFormats({ nav: "launcher", nav_desktop: "topbar" })).toEqual({
      phone: "launcher",
      desktop: "topbar",
    });
  });

  it("puts the bar, the island and the capsule at the edge chosen, the rest where they are", () => {
    expect(navPlaceOf("bar", undefined)).toBe("bottom");
    expect(navPlaceOf("island", "top")).toBe("top");
    expect(navPlaceOf("seg", undefined)).toBe("top");
    expect(navPlaceOf("seg", "bottom")).toBe("bottom");
    for (const format of ["sheet", "fab", "launcher"] as const) {
      expect(navPlaceOf(format, "top")).toBeNull();
      expect(NAV_PHONE_SETTINGS[format]).not.toContain("place");
    }
  });

  it("shows only the settings the chosen formats draw", () => {
    expect(Object.keys(NAV_PHONE_SETTINGS).sort()).toEqual([...BUILDER_NAV_FORMATS].sort());
    expect([...navSettingsShown("island", "column")].sort()).toEqual(
      ["active", "height", "icon", "labels", "place", "position"].sort()
    );
    // Only the island is aligned, only the bar and the island have a height.
    for (const format of BUILDER_NAV_FORMATS) {
      expect(NAV_PHONE_SETTINGS[format].includes("position")).toBe(format === "island");
      expect(NAV_PHONE_SETTINGS[format].includes("height")).toBe(
        format === "bar" || format === "island"
      );
    }
    // The sheet names every item: its labels show only for the bar on top of a computer.
    expect(navSettingsShown("sheet", "column").has("labels")).toBe(false);
    expect(navSettingsShown("sheet", "topbar").has("labels")).toBe(true);
    expect([...navSettingsShown("launcher", "launcher")]).toEqual(["icon"]);
    expect(NAV_DESKTOP_SETTINGS.column).not.toContain("height");
  });

  it("offers «As in the core» for the labels only where it has a look of its own", () => {
    const all = ["auto", "always", "active", "none"];
    expect(navLabelsShown("island", "column")).toEqual({ values: all, own: "auto" });
    expect(navLabelsShown("bar", "topbar")).toEqual({ values: all, own: "auto" });
    // The capsule without a choice is icons, the bar on top names: together a look of its own.
    expect(navLabelsShown("seg", "topbar")).toEqual({ values: all, own: "auto" });
    expect(navLabelsShown("seg", "column")).toEqual({ values: all.slice(1), own: "none" });
    expect(navLabelsShown("sheet", "topbar")).toEqual({ values: all.slice(1), own: "always" });
  });

  it("knows the core's sections and the pages of plugins", () => {
    expect(navItemKnown("home")).toBe(true);
    expect(navItemKnown("bonus-wheel:wheel")).toBe(true);
    expect(navItemKnown("admin")).toBe(false);
  });
});
