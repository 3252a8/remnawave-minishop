import { describe, expect, it } from "vitest";
import {
  menuPluginPages,
  movedItem,
  navItemEntries,
  navItemRows,
  toggledItem,
} from "./themeNavEditor";

const pages = [{ id: "wheel:spin", label: "Wheel" }];

describe("the items of the menu in the theme editor", () => {
  it("lists every item once: the theme's first, then the core's and the plugins'", () => {
    const rows = navItemRows(
      [{ id: "devices" }, { id: "wheel:spin", hidden: true }, { id: "home", hidden: true }],
      pages
    );
    expect(rows.map((row) => row.id)).toEqual([
      "devices",
      "wheel:spin",
      "home",
      "invite",
      "partner",
      "support",
      "settings",
    ]);
    expect(rows[1]).toEqual({ id: "wheel:spin", hidden: true, plugin: true, label: "Wheel" });
    // Home is never hidden.
    expect(rows[2].hidden).toBe(false);
  });

  it("moves and hides rows; home and the settings stay", () => {
    const rows = navItemRows(undefined, pages);
    expect(movedItem(rows, 6, 0)[0].id).toBe("wheel:spin");
    expect(toggledItem(rows, "devices").find((row) => row.id === "devices")?.hidden).toBe(true);
    expect(toggledItem(rows, "settings")).toEqual(rows);
  });

  it("writes every item and keeps the pages of plugins not installed now", () => {
    const before = [{ id: "gone:page" }, { id: "devices", hidden: true }];
    const rows = navItemRows(before, pages);
    expect(rows.some((row) => row.id === "gone:page")).toBe(false);
    const entries = navItemEntries(rows, before);
    expect(entries?.[0]).toEqual({ id: "devices", hidden: true });
    expect(entries?.at(-1)).toEqual({ id: "gone:page" });
  });

  it("writes nothing once the menu is as the core draws it again", () => {
    const rows = navItemRows(undefined, pages);
    const lower = movedItem(rows, 0, 1);
    expect(navItemEntries(lower, undefined, pages)).toHaveLength(rows.length);
    expect(navItemEntries(movedItem(lower, 1, 0), undefined, pages)).toBeUndefined();
    const off = toggledItem(rows, "devices");
    expect(navItemEntries(toggledItem(off, "devices"), undefined, pages)).toBeUndefined();
    // The page of a plugin not installed now is not lost with it.
    expect(navItemEntries(rows, [{ id: "gone:page" }], pages)).toHaveLength(rows.length + 1);
  });

  it("reads the pages enabled plugins put in the menu", () => {
    expect(
      menuPluginPages({
        installations: {
          wheel: { enabled: true, user_pages: [{ id: "wheel:spin", label: "Wheel" }, { id: "x" }] },
          off: { enabled: false, user_pages: [{ id: "off:page", label: "Off" }] },
        },
      })
    ).toEqual(pages);
    expect(menuPluginPages(null)).toEqual([]);
  });
});
