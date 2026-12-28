import { describe, expect, it } from "vitest";
import type { ThemeBuilder } from "$lib/theme/builder";
import { compiledBuilderFields } from "$lib/theme/builderCompile";
import {
  changedScreenBlock,
  movedScreenBlock,
  screenAlignOf,
  screenBlocksOf,
  toggledScreenBlock,
  withScreenAlign,
  withScreenBlocks,
  withScreenDesktop,
  withScreenPreset,
} from "./themeScreenEditor";
import { withBlockWidth } from "./themeBlockWidths";
import { SCREEN_PRESETS } from "./themeScreenPresets";

const builder = (cabinet: unknown = {}) =>
  ({ schema_version: 1, theme_api: 2, screens: { cabinet } }) as unknown as ThemeBuilder;
const types = (next: ThemeBuilder, screen: "devices" | "support" = "devices") =>
  screenBlocksOf(next, screen).map((block) => block.type);

describe("the editor of the cabinet's screens", () => {
  it("moves, hides and changes blocks", () => {
    const rows = builder({
      devices: {
        blocks: [{ type: "summary" }, { type: "topup" }, { type: "list", variant: "list" }],
      },
    });
    const moved = movedScreenBlock(rows, "devices", 2, 0);
    expect(types(moved)).toEqual(["list", "summary", "topup"]);
    expect(moved.screens?.cabinet?.devices?.blocks?.[0]).toEqual({ type: "list", variant: "list" });
    // The list always stays.
    expect(toggledScreenBlock(moved, "devices", "list")).toBe(moved);
    const hidden = toggledScreenBlock(moved, "devices", "topup");
    expect(hidden.screens?.cabinet?.devices?.blocks?.[2]).toEqual({ type: "topup", hidden: true });
    const widen = (from: ThemeBuilder, width: 6 | 2) =>
      withScreenBlocks(from, "devices", "phone", (blocks) =>
        withBlockWidth(blocks, "summary", { device: "desktop", width })
      );
    const wide = widen(changedScreenBlock(hidden, "devices", "summary", { variant: "number" }), 2);
    expect(wide.screens?.cabinet?.devices?.blocks?.[1]).toEqual({
      type: "summary",
      variant: "number",
      width: 2,
    });
    expect(widen(wide, 6).screens?.cabinet?.devices?.blocks?.[1]).toEqual({
      type: "summary",
      variant: "number",
    });
  });

  it("puts a starting layout in one change, a computer's list with it", () => {
    const chat = SCREEN_PRESETS.support.find((preset) => preset.id === "chat")!;
    const next = withScreenPreset(builder({ support: { align: "center" } }), "support", chat);
    expect(types(next, "support")).toEqual(["chat", "start", "list", "help"]);
    expect(screenBlocksOf(next, "support").at(-1)).toEqual({ type: "help" });
    expect(screenBlocksOf(next, "support", "desktop").slice(0, 3)).toEqual([
      { type: "start" },
      { type: "list", width: 2 },
      { type: "chat", width: 4 },
    ]);
    // The place stays as it was.
    expect(screenAlignOf(next, "support")).toBe("center");
    // The core's own layout drops a computer's list.
    const core = withScreenPreset(next, "support", SCREEN_PRESETS.support[0]);
    expect(core.screens?.cabinet?.support?.desktop).toBeUndefined();
    const pass = SCREEN_PRESETS.settings.find((preset) => preset.id === "pass")!;
    expect(
      compiledBuilderFields(withScreenPreset(builder(), "settings", pass)).layout?.settings
    ).toMatchObject({
      variant: { profile: "pass", account: "values", general: "foot" },
      desktop: { width: { profile: 2, account: 4 } },
    });
  });

  it("writes the core's place as none", () => {
    const start = builder();
    expect(screenAlignOf(start, "devices")).toBe("start");
    expect(withScreenAlign(start, "devices", "start").screens?.cabinet?.devices?.align).toBe(
      undefined
    );
    const desktop = withScreenDesktop(start, "devices", true);
    expect(screenBlocksOf(desktop, "devices", "desktop").map((block) => block.type)).toEqual([
      "summary",
      "topup",
      "list",
    ]);
    expect(
      withScreenDesktop(desktop, "devices", false).screens?.cabinet?.devices?.desktop
    ).toBeUndefined();
  });
});
