import { describe, expect, it } from "vitest";
import {
  defaultHomeOrder,
  HOME_BLOCKS,
  homeBlocks,
  homeCells,
  themeHomeLayout,
} from "./homeLayout";

describe("home layout", () => {
  it("keeps the core's order and moves the offers below the subscription when crowded", () => {
    expect(defaultHomeOrder(false)).toEqual([
      "logo",
      "sections",
      "hero",
      "banners",
      "offers",
      "subscription",
      "traffic",
      "premium_traffic",
      "trial",
      "server_status",
      "actions",
    ]);
    expect(defaultHomeOrder(true)).toEqual([
      "logo",
      "sections",
      "hero",
      "banners",
      "subscription",
      "traffic",
      "premium_traffic",
      "trial",
      "offers",
      "server_status",
      "actions",
    ]);
    // The devices and the balance are drawn only when a theme lists them, the sections too
    // unless they stand for the menu.
    for (const crowded of [false, true])
      expect([...defaultHomeOrder(crowded), "devices", "balance"].sort()).toEqual(
        [...HOME_BLOCKS].sort()
      );
  });
});

describe("home layout of a theme", () => {
  const entry = {
    layout: {
      home: {
        order: ["actions", "subscription", "wheel", "actions"],
        hidden: ["offers", "actions"],
        logo_hidden: true,
        desktop: { order: ["subscription", "traffic"], hidden: ["banners"], columns: 2 },
      },
    },
  };

  it("reads the layout leniently and never hides the main buttons", () => {
    expect(themeHomeLayout({})).toBeNull();
    expect(themeHomeLayout({ layout: { home: 3 } })).toBeNull();
    expect(themeHomeLayout(entry)).toEqual({
      order: ["actions", "subscription"],
      hidden: ["offers"],
      logoHidden: true,
      term: false,
      desktop: {
        order: ["subscription", "traffic"],
        hidden: ["banners"],
        width: {},
        variant: {},
        columns: 2,
      },
      hero: null,
      width: {},
      variant: {},
      buttons: { layout: "", order: [], hidden: [] },
      align: "",
      spacing: {},
    });
    // A hero keeps only what it knows: an address of another site is no picture.
    expect(
      themeHomeLayout({
        layout: { home: { hero: { view: "own", size: "x", picture: "https://e.com/a.png" } } },
      })?.hero
    ).toEqual({ view: "own", size: "", picture: "", frames: {}, pixelated: false });
  });

  it("puts the theme's blocks first and the rest in the core's order", () => {
    const layout = themeHomeLayout(entry);
    // The sections that stand for the menu come first when a theme does not place them;
    // the hidden logo is left out.
    expect(homeBlocks(layout, { crowded: true, wide: false, launcher: true })).toEqual([
      "sections",
      "hero",
      "actions",
      "subscription",
      "banners",
      "traffic",
      "premium_traffic",
      "trial",
      "server_status",
    ]);
    expect(homeBlocks(layout, { crowded: false, wide: true })).toEqual([
      "hero",
      "subscription",
      "traffic",
      "premium_traffic",
      "offers",
      "trial",
      "server_status",
      "actions",
    ]);
    // A theme that only hides blocks keeps the core's order, crowded or not.
    const hiding = themeHomeLayout({ layout: { home: { hidden: ["offers"] } } });
    expect(homeBlocks(hiding, { crowded: true, wide: false, launcher: true })).toEqual(
      defaultHomeOrder(true).filter((block) => block !== "offers")
    );
    expect(homeBlocks(null, { crowded: false, wide: true, launcher: true })).toEqual(
      defaultHomeOrder(false)
    );
    // A theme's place for them is kept.
    const placed = themeHomeLayout({ layout: { home: { order: ["subscription", "sections"] } } });
    expect(homeBlocks(placed, { crowded: false, wide: false }).slice(0, 4)).toEqual([
      "logo",
      "hero",
      "subscription",
      "sections",
    ]);
  });

  it("shows the sections as tiles when a theme lists them, and always without a menu", () => {
    const shown = (home: Record<string, unknown> | null, launcher: boolean, wide = false) =>
      homeBlocks(home && themeHomeLayout({ layout: { home } }), { crowded: false, wide, launcher });
    // The shop without a theme's arrangement: only instead of the menu.
    expect(shown(null, false)).not.toContain("sections");
    expect(shown(null, true)).toContain("sections");
    expect(shown({ order: ["subscription"] }, false)).not.toContain("sections");
    // Listed, they stand where the theme put them, whatever the menu.
    const order = ["logo", "subscription", "sections"];
    expect(shown({ order }, false).indexOf("sections")).toBeGreaterThan(
      shown({ order }, false).indexOf("subscription")
    );
    // Hidden, they come back only where there is no other way to the sections.
    expect(shown({ order, hidden: ["sections"] }, false)).not.toContain("sections");
    expect(shown({ order, hidden: ["sections"] }, true).slice(-8)).toContain("sections");
    // A computer's own list says it for the computer.
    const desktop = { order, hidden: ["sections"], desktop: { order } };
    expect(shown(desktop, false)).not.toContain("sections");
    expect(shown(desktop, false, true)).toContain("sections");
  });

  it("gives every block its width and variant, the devices only when listed", () => {
    const layout = themeHomeLayout({
      layout: {
        home: {
          order: ["logo", "subscription", "devices", "balance"],
          width: { devices: 3, balance: 3, subscription: 7 },
          variant: { logo: "big", devices: "slots", traffic: "spin" },
          hidden: ["offers"],
          buttons: { layout: "pair", order: ["support", "pay"], hidden: ["install"] },
          align: "center",
          spacing: { gap: 20, pad: 99 },
        },
      },
    });
    const cells = homeCells(layout, { crowded: false, wide: false, launcher: true });
    expect(cells.map((cell) => cell.type).slice(0, 3)).toEqual(["logo", "sections", "hero"]);
    expect(cells.slice(3, 6)).toEqual([
      { type: "subscription", variant: "card", width: 6, hidden: false },
      { type: "devices", variant: "slots", width: 3, hidden: false },
      { type: "balance", variant: "num", width: 3, hidden: false },
    ]);
    expect(cells[0]).toEqual({ type: "logo", variant: "big", width: 6, hidden: false });
    expect(cells.find((cell) => cell.type === "traffic")?.variant).toBe("bar");
    expect(cells.some((cell) => cell.type === "offers")).toBe(false);
    expect(layout?.buttons).toEqual({
      layout: "pair",
      order: ["support", "pay"],
      hidden: ["install"],
    });
    expect([layout?.align, layout?.spacing]).toEqual(["center", { gap: 20 }]);
    // An older list: the premium traffic stays under the traffic, hidden with it.
    const older = themeHomeLayout({
      layout: { home: { order: ["subscription", "traffic", "actions"], hidden: ["traffic"] } },
    });
    const types = homeBlocks(older, { crowded: false, wide: false });
    expect(types).not.toContain("traffic");
    expect(types).not.toContain("premium_traffic");
    const shown = homeBlocks(
      themeHomeLayout({ layout: { home: { order: ["traffic", "subscription"] } } }),
      { crowded: false, wide: false }
    );
    expect(shown.indexOf("premium_traffic")).toBe(shown.indexOf("traffic") + 1);
    // Without listing them a theme has no devices, nor balance.
    const plain = homeCells(themeHomeLayout({ layout: { home: { order: ["traffic"] } } }), {
      crowded: false,
      wide: false,
    });
    expect(plain.some((cell) => cell.type === "devices" || cell.type === "balance")).toBe(false);
  });
});
