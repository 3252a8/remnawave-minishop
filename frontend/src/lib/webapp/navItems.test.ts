import { describe, expect, it, vi } from "vitest";
import { coreNavEntries, navEntries, type NavInput } from "./navItems";

function input(overrides: Partial<NavInput> = {}): NavInput {
  const action = () => vi.fn();
  return {
    activeTab: "home",
    screen: "home",
    pathname: "/",
    labels: {
      home: "Home",
      invite: "Bonuses",
      partner: "Partner",
      devices: "Devices",
      support: "Support",
      settings: "Settings",
    },
    bonuses: true,
    partner: false,
    devices: true,
    support: true,
    supportAttention: false,
    settingsAttention: false,
    settingsChild: false,
    actions: {
      home: action(),
      invite: action(),
      partner: action(),
      devices: action(),
      support: action(),
      settings: action(),
    },
    extensions: [{ id: "wheel:spin", path: "/x/wheel/spin", label: "Wheel", icon: "gift" }],
    openExtension: vi.fn(),
    ...overrides,
  };
}

describe("the items of the cabinet's menu", () => {
  it("lists the sections the shop has on, then the pages of plugins", () => {
    expect(coreNavEntries(input()).map((entry) => entry.id)).toEqual([
      "home",
      "invite",
      "devices",
      "support",
      "settings",
      "wheel:spin",
    ]);
    const off = coreNavEntries(input({ bonuses: false, devices: false, support: false }));
    expect(off.map((entry) => entry.id)).toEqual(["home", "settings", "wheel:spin"]);
  });

  it("marks the current item, the settings over their own pages and what waits", () => {
    const entries = coreNavEntries(
      input({
        activeTab: "settings",
        screen: "security",
        settingsChild: true,
        supportAttention: true,
      })
    );
    const settings = entries.find((entry) => entry.id === "settings");
    expect(settings).toMatchObject({ current: false, parent: true });
    expect(entries.find((entry) => entry.id === "support")?.attention).toBe(true);
    const plugin = coreNavEntries(input({ screen: "extensions", pathname: "/x/wheel/spin" })).at(
      -1
    );
    expect(plugin).toMatchObject({ id: "wheel:spin", current: true, plugin: true, icon: "gift" });
  });

  it("opens a plugin's page by its path", () => {
    const opened = input();
    coreNavEntries(opened).at(-1)?.select();
    expect(opened.openExtension).toHaveBeenCalledWith("/x/wheel/spin");
  });

  it("keeps the theme's order and never loses a plugin's page", () => {
    const layout = { order: ["wheel:spin", "settings"], hidden: ["invite"] };
    expect(navEntries(input(), layout).map((entry) => entry.id)).toEqual([
      "wheel:spin",
      "settings",
      "home",
      "devices",
      "support",
    ]);
    const later = input({
      extensions: [
        { id: "wheel:spin", path: "/a", label: "Wheel", icon: "gift" },
        { id: "new:page", path: "/b", label: "New", icon: "unknown" },
      ],
    });
    const ids = navEntries(later, layout).map((entry) => entry.id);
    expect(ids.at(-1)).toBe("new:page");
    expect(navEntries(later, layout).at(-1)?.icon).toBe("star");
  });
});
