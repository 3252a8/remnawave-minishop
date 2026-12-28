import { describe, expect, it } from "vitest";
import { reloadsFrontend } from "./saveAppearance";

describe("settings the Mini App starts with", () => {
  it("reload it when saved, others do not", () => {
    expect(reloadsFrontend(["WEBAPP_LOGO_URL"])).toBe(true);
    expect(reloadsFrontend(["WEBAPP_USER_THEME_MODE_ENABLED", "SUPPORT_URL"])).toBe(true);
    expect(reloadsFrontend(["SUPPORT_URL"])).toBe(false);
  });
});
