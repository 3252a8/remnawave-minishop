import { describe, expect, it } from "vitest";
import {
  DEMO_SHEET_PREFIX,
  demoSheetId,
  demoThemeSheetHref,
  storeDemoThemeSheet,
} from "./demoThemeSheets";
import { themeCssHref } from "./themeStyle";
import type { ThemeEntry } from "$lib/admin/appearanceOptions";

describe("demo theme sheets", () => {
  it("names a sheet by its theme and its text", () => {
    const id = demoSheetId("neon", ".a{}");
    expect(id.startsWith("neon.")).toBe(true);
    expect(demoSheetId("neon", ".a{}")).toBe(id);
    expect(demoSheetId("neon", ".b{}")).not.toBe(id);
  });

  it("draws a kept sheet in the page that kept it, also without storage", async () => {
    const id = await storeDemoThemeSheet("neon", ".app-shell{outline:1px solid red}");
    const href = demoThemeSheetHref(DEMO_SHEET_PREFIX + id);
    expect(href.startsWith("blob:")).toBe(true);
    expect(themeCssHref({ key: "neon", css_url: DEMO_SHEET_PREFIX + id } as ThemeEntry)).toBe(href);
  });

  it("gives nothing for a sheet it has not read, and nothing for other names", () => {
    expect(demoThemeSheetHref(DEMO_SHEET_PREFIX + "other.0.0")).toBe("");
    expect(demoThemeSheetHref("blob:https://demo/1")).toBe("");
    expect(themeCssHref({ key: "x", css_url: "blob:https://demo/1" } as ThemeEntry)).toBe("");
  });
});
