import { describe, expect, it } from "vitest";
import type { ThemeBuilder } from "./builder";
import { compiledBuilderFields } from "./builderCompile";
import { screenBlocks } from "./screensBuilder";

const builder = (cabinet: unknown) =>
  ({ schema_version: 1, theme_api: 2, screens: { cabinet } }) as unknown as ThemeBuilder;

describe("the other screens of the cabinet in builder.json", () => {
  it("compile into the entry as the server compiles them", () => {
    // test_screens_composition_schema.py compiles the same settings.
    const fields = compiledBuilderFields(
      builder({
        devices: {
          blocks: [
            { type: "summary", variant: "number", width: 2 },
            { type: "list", variant: "shelf", width: 4 },
            { type: "topup", hidden: true },
          ],
          desktop: { blocks: [{ type: "list", variant: "focus" }] },
          align: "center",
          spacing: { gap: 20 },
        },
        settings: {
          blocks: [
            { type: "codes", hidden: true },
            { type: "profile", variant: "pass" },
          ],
        },
        support: { blocks: [{ type: "chat" }, { type: "list", variant: "statuses" }] },
      })
    );
    expect(fields.layout).toEqual({
      devices: {
        order: ["summary", "list", "topup"],
        hidden: ["topup"],
        width: { summary: 2, list: 4 },
        variant: { summary: "number", list: "shelf" },
        desktop: { order: ["list"], hidden: [], variant: { list: "focus" } },
        align: "center",
        spacing: { gap: 20 },
      },
      settings: {
        order: ["codes", "profile"],
        hidden: ["codes"],
        variant: { profile: "pass" },
      },
      support: { order: ["chat", "list"], hidden: [], variant: { list: "statuses" } },
    });
  });

  it("shows every block, those listed first", () => {
    const cabinet = builder({
      devices: { blocks: [{ type: "list", variant: "list" }] },
      settings: { blocks: [{ type: "general" }, { type: "codes", hidden: true }] },
    }).screens?.cabinet;
    expect(screenBlocks(cabinet, "devices")).toEqual([
      { type: "list", variant: "list" },
      { type: "summary" },
      { type: "topup" },
    ]);
    expect(screenBlocks(cabinet, "settings").map((block) => block.type)).toEqual([
      "general",
      "look",
      "codes",
      "profile",
      "account",
      "menu",
    ]);
    // The conversation comes hidden until the theme shows it, the help is on.
    expect(screenBlocks(cabinet, "support")).toEqual([
      { type: "start" },
      { type: "help" },
      { type: "list" },
      { type: "chat", hidden: true },
    ]);
  });
});
