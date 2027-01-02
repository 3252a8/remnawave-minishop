import { describe, expect, it } from "vitest";

import { withPreviewLogin, type BuilderPreviewLogin } from "./builderPreview.svelte";

const login: BuilderPreviewLogin = {
  title: "Shop",
  authProviders: ["telegram"],
  emailAuthEnabled: false,
  compactLoginEnabled: false,
  wideAuthProviders: [],
  registrationInviteOnlyEnabled: false,
  maintenanceModeEnabled: false,
  maintenanceAutoEnabled: false,
  primaryColor: "#ff3366",
  telegramOAuthClientId: 0,
};
const theme = (key: string, accent: string, use_primary_accent = true) => ({
  key,
  use_primary_accent,
  tokens: { accent, bg: "#000000" },
});
const config = {
  primaryColor: "#00FE7A",
  maintenanceModeEnabled: true,
  themesCatalog: {
    default_theme: "dark",
    themes: [theme("dark", "#00fe7a"), theme("own", "#123456"), theme("file", "#00fe7a", false)],
  },
};

describe("the sign-in screen of the settings", () => {
  it("leaves the page's config alone without a draft", () => {
    expect(withPreviewLogin(config, null)).toBe(config);
  });

  it("gives the shop's new colour to the themes without an accent of their own", () => {
    const shown = withPreviewLogin(config, login);
    expect(shown.primaryColor).toBe("#ff3366");
    expect(shown.themesCatalog.themes.map(({ tokens }) => tokens.accent)).toEqual([
      "#ff3366",
      "#123456",
      "#00fe7a",
    ]);
    expect(withPreviewLogin(config, { ...login, primaryColor: "" }).themesCatalog).toBe(
      config.themesCatalog
    );
  });

  it("keeps the maintenance the shop has turned on by itself", () => {
    const closed = (draft: Partial<BuilderPreviewLogin>) =>
      withPreviewLogin(config, { ...login, ...draft }).maintenanceModeEnabled;
    expect(closed({})).toBe(false);
    expect(closed({ maintenanceAutoEnabled: true })).toBe(true);
    expect(closed({ maintenanceModeEnabled: true })).toBe(true);
  });
});
