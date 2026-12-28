import { describe, expect, it } from "vitest";
import type { ThemeBuilder } from "$lib/theme/builder";
import { moved, type CompositionBlock } from "$lib/theme/composition";
import { withPluginHidden, type CabinetPluginBlock } from "./themePluginBlocks";
import {
  movablePlugins,
  movedRow,
  orderRows,
  placeOf,
  pluginItem,
  returnedRow,
} from "./themePluginOrder";
import { withBlockWidth } from "./themeBlockWidths";
import { movedScreenBlock, screenBlocksOf } from "./themeScreenEditor";

const slot = (view: string, target: string, order = 100, placement = "before") =>
  ({
    block: `plugin.w.${view}`,
    screen: "invite",
    plugin: "Wheel",
    label: view,
    target,
    placement,
    order,
  }) as CabinetPluginBlock;
const gifts = "user.invite.gifts";
const all = [
  slot("dd", gifts, 3),
  slot("aa", gifts, 1),
  slot("bb", gifts, 2),
  slot("top", "user.invite.content"),
  slot("end", "user.invite.cards"),
  slot("under", "user.invite.codes", 1, "after"),
  slot("instead", "user.invite.codes", 1, "replace"),
];
const plugins = movablePlugins(all, "invite");
const core: CompositionBlock<string>[] = [
  { type: "gifts" },
  { type: "codes" },
  { type: "referrals" },
];
/** The names of the rows, a star after a block that only keeps its place. */
const names = (blocks: readonly CompositionBlock<string>[]) =>
  blocks.map(({ type, kept }) => type.replace("plugin.w.", "") + (kept ? "*" : "")).join(" ");
const rows = (blocks: typeof core) => names(orderRows(blocks, plugins)).replaceAll("*", "");

describe("the blocks of plugins in «Order»", () => {
  it("stand where their plugin put them until they are touched", () => {
    expect(rows(core)).toBe("top aa bb dd gifts codes under referrals end");
  });

  it("move to any row, and no other row changes its place", () => {
    const starts = [core, movedRow(core, plugins, 3, 4), movedRow(core, plugins, 0, 5)];
    for (const blocks of starts) {
      const before = rows(blocks).split(" ");
      for (const [from, name] of before.entries())
        for (const to of before.keys()) {
          if (from === to || core.some((block) => block.type === name)) continue;
          const wanted = moved(before, from, to);
          expect(rows(movedRow(blocks, plugins, from, to))).toBe(wanted.join(" "));
        }
    }
    // Only the moved one is written, and the neighbours left on the other side of it.
    expect(names(movedRow(core, plugins, 3, 4))).toBe("gifts dd codes referrals");
    expect(names(movedRow(core, plugins, 1, 3))).toBe("bb* dd* aa gifts codes referrals");
  });

  it("go along with the core's block they stand beside", () => {
    const next = movedRow(core, plugins, 4, 5);
    expect(names(next)).toBe("codes gifts referrals");
    expect(rows(next)).toBe("top codes under aa bb dd gifts referrals end");
    expect(names(movedRow(next, plugins, 6, 5))).toBe("gifts codes referrals");
  });

  it("stay in the whole row when the core's block under them takes a part of it", () => {
    for (const device of ["desktop", "phone"] as const) {
      const next = withBlockWidth(core, "gifts", { device, width: 3 }, { plugins });
      expect(names(next)).toBe("aa* bb* dd* gifts codes referrals");
      expect(rows(next)).toBe(rows(core));
      expect(next.map(({ width }) => width ?? 6)).toEqual([
        ...[6, 6, 6],
        device === "desktop" ? 3 : 6,
        ...[6, 6],
      ]);
      // The whole row again writes nothing more.
      expect(withBlockWidth(next, "gifts", { device, width: 6 }, { plugins })).toHaveLength(6);
    }
  });

  it("under a block stand in its column, and their row says so", () => {
    const next = withBlockWidth(core, "codes", { device: "desktop", width: 3 }, { plugins });
    expect(names(next)).toBe("gifts codes referrals");
    const under: CompositionBlock<string> = { type: "plugin.w.under" };
    expect(placeOf(under, next, plugins).width).toBe(3);
    expect(placeOf({ type: "plugin.w.end" }, next, plugins)).toEqual({ type: "plugin.w.end" });
  });

  it("take a width in their place and go back to the plugin's own", () => {
    const next = withBlockWidth(core, "plugin.w.bb", { device: "desktop", width: 3 }, { plugins });
    expect(names(next)).toBe("aa* bb gifts codes referrals");
    expect(next[1].width).toBe(3);
    expect(returnedRow(next, plugins, "plugin.w.bb")).toEqual(core);
    expect(returnedRow(movedRow(core, plugins, 1, 7), plugins, "plugin.w.aa")).toEqual(core);
  });

  it("keep the place of a plugin that is gone, without a row", () => {
    const placed = movedRow(core, plugins, 3, 5);
    const left = plugins.filter((plugin) => plugin.block !== "plugin.w.dd");
    expect(names(orderRows(placed, left))).not.toContain("dd");
    // A row moved without it leaves it where it was.
    expect(names(movedRow(placed, left, 1, 3))).toContain("codes dd");
  });

  it("say what the theme does with them", () => {
    const at = (key: string, params?: Record<string, unknown>) =>
      params ? `${key}:${params.block}` : key;
    const empty: ThemeBuilder = { schema_version: 1, theme_api: 2 };
    const item = (builder: ThemeBuilder, hidden = false) =>
      pluginItem(at, builder, all[0], "half", [{ type: "gifts", hidden }], (type) => type);
    expect(item(empty)).toMatchObject({ name: "Wheel · dd", hidden: false, dim: false });
    expect(item(empty).note).toContain("half");
    expect(item(empty, true)).toMatchObject({ dim: true, note: "theme_builder_plugin_with:gifts" });
    const off = withPluginHidden(empty, "invite", "plugin.w.dd", true);
    expect(item(off).hidden).toBe(true);
    // Through the editor of the screen: the list of the draft, in one change.
    const next = movedScreenBlock(empty, "bonuses", 3, 4, "phone", plugins);
    expect(names(screenBlocksOf(next, "bonuses"))).toBe("gifts dd codes referrals");
  });
});
