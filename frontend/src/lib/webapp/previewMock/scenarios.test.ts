import { beforeEach, describe, expect, it } from "vitest";

import { DEV_MOCK } from "./devMock.js";
import { applyDemoDataset, applyPreviewMock } from "./scenarios.js";

/** The view of the subscription of the active theme of the demo. */
function homeView(): unknown {
  const catalog = DEV_MOCK.config.themesCatalog;
  return catalog.themes.find((theme) => theme.key === catalog.default_theme)?.looks?.home_view;
}

describe("preview mock scenarios", () => {
  beforeEach(() => {
    DEV_MOCK.data.settings.user_balance_enabled = false;
    DEV_MOCK.data.balance.enabled = false;
    for (const catalog of [DEV_MOCK.config.themesCatalog, DEV_MOCK.data.themes_catalog]) {
      catalog.themes = catalog.themes.map((theme) => {
        const { home_view: _view, ...looks } = theme.looks || {};
        return { ...theme, looks };
      });
    }
    DEV_MOCK.config.serverStatusInternal = false;
    DEV_MOCK.config.serverStatusShowOnHome = false;
    DEV_MOCK.config.authProviders = ["telegram", "email"];
    DEV_MOCK.data.settings.auth_providers = ["telegram", "email"];
    applyDemoDataset();
  });

  it("keeps optional home widgets disabled in the default demo dataset", () => {
    expect(DEV_MOCK.data.settings.user_balance_enabled).toBe(false);
    expect(DEV_MOCK.data.balance.enabled).toBe(false);
    expect(DEV_MOCK.data.balance.amount_minor).toBe(0);
    expect(DEV_MOCK.data.balance.amount).toBe("0.00");
    expect(DEV_MOCK.data.balance.sources).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ id: "user", amount_minor: 0, amount: "0.00" }),
      ])
    );
    expect(homeView()).toBeUndefined();
    expect(DEV_MOCK.config.serverStatusInternal).toBe(false);
    expect(DEV_MOCK.config.serverStatusShowOnHome).toBe(false);
  });

  it("models grouped referral bonuses for multiple period tariffs", () => {
    expect(DEV_MOCK.data.referral.bonus_details).toHaveLength(2);
    expect(DEV_MOCK.data.referral.bonus_details).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ type: "tariff_summary", tariff_key: "standard" }),
        expect.objectContaining({ type: "tariff_summary", tariff_key: "premium" }),
      ])
    );
  });

  it("enables user balance only in the dedicated preset", () => {
    applyPreviewMock("user-balance");

    expect(DEV_MOCK.data.settings.user_balance_enabled).toBe(true);
    expect(DEV_MOCK.data.balance.enabled).toBe(true);
    expect(DEV_MOCK.data.balance.amount_minor).toBe(128_450);
    expect(DEV_MOCK.data.balance.amount).toBe("1284.50");
    expect(homeView()).toBeUndefined();
  });

  it("enables compact home only in the dedicated preset", () => {
    applyPreviewMock("compact");

    expect(homeView()).toBe("compact");
    expect(DEV_MOCK.data.settings.user_balance_enabled).toBe(false);
    expect(DEV_MOCK.data.balance.enabled).toBe(false);
    expect(DEV_MOCK.config.serverStatusShowOnHome).toBe(false);
  });

  it("enables server status only in the dedicated preset", () => {
    applyPreviewMock("server-status");

    expect(DEV_MOCK.config.serverStatusInternal).toBe(true);
    expect(DEV_MOCK.config.serverStatusShowOnHome).toBe(true);
    expect(homeView()).toBeUndefined();
    expect(DEV_MOCK.data.settings.user_balance_enabled).toBe(false);
    expect(DEV_MOCK.data.balance.enabled).toBe(false);
  });

  it("offers Google login in the auth preset", () => {
    applyPreviewMock("auth");

    expect(DEV_MOCK.config.authProviders).toContain("google");
    expect(DEV_MOCK.data.settings.auth_providers).toContain("google");
  });
});
