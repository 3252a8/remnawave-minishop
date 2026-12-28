import { describe, expect, it } from "vitest";
import {
  cabinetPluginBlocks,
  pluginRows,
  withoutPlugin,
  withPluginHidden,
} from "./themePluginBlocks";
import type { ThemeBuilder } from "$lib/theme/builder";
import { compiledLayout } from "$lib/theme/builderCompile";

const empty: ThemeBuilder = { schema_version: 1, theme_api: 2 };
const blocks = cabinetPluginBlocks({
  installations: {
    wheel: {
      name: "Wheel",
      user_blocks: [
        { block: "plugin.wheel.strip", screen: "home", label: "Status" },
        { block: "plugin.wheel.strip", screen: "invite", label: "Wheel" },
        { block: "nope", screen: "home" },
      ],
    },
    off: { enabled: false, user_blocks: [{ block: "plugin.off.card", screen: "home" }] },
  },
});

describe("«Plugins» of the theme editor", () => {
  it("lists the blocks of a screen by the plugin and the block", () => {
    const names = (screen: "home" | "invite") =>
      pluginRows(empty, blocks, screen).map((row) => row.name);
    expect(names("home")).toEqual(["Wheel · Status"]);
    expect(names("invite")).toEqual(["Wheel"]);
  });

  it("hides on one screen, lays nothing out and leaves nothing when shown again", () => {
    const next = withPluginHidden(empty, "home", "plugin.wheel.strip", true);
    expect(compiledLayout(next)).toEqual({ plugins: { home: { hidden: ["plugin.wheel.strip"] } } });
    expect(pluginRows(next, blocks, "home")[0].hidden).toBe(true);
    expect(pluginRows(next, blocks, "invite")[0].hidden).toBe(false);
    expect(withPluginHidden(next, "home", "plugin.wheel.strip", false)).toEqual(empty);
  });

  it("keeps the setting of a plugin that is gone until it is removed", () => {
    const next = withPluginHidden(empty, "home", "plugin.gone.card", true);
    const row = pluginRows(next, blocks, "home").at(-1);
    expect(row).toEqual({
      block: "plugin.gone.card",
      name: "gone.card",
      hidden: true,
      missing: true,
    });
    expect(withPluginHidden(next, "home", "plugin.gone.card", false)).toEqual(empty);
  });

  it("removes a gone plugin's block from the lists and from the hidden", () => {
    const block = "plugin.gone.card";
    const list = { blocks: [{ type: "gifts" }, { type: block, width: 3 }] };
    const placed = {
      ...empty,
      screens: { cabinet: { bonuses: { ...list, desktop: list } } },
    } as unknown as ThemeBuilder;
    expect(pluginRows(placed, blocks, "invite").at(-1)).toMatchObject({ block, hidden: false });
    const next = withoutPlugin(withPluginHidden(placed, "invite", block, true), "invite", block);
    expect(JSON.stringify(next)).not.toContain(block);
    expect(next.screens?.cabinet?.bonuses?.desktop?.blocks).toEqual([{ type: "gifts" }]);
  });
});
