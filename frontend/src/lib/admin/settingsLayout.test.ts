import { describe, expect, it } from "vitest";
import manifest from "../webapp/settingsManifest.generated.json";
import {
  paymentProviderGroups,
  placeSettings,
  resolveSettingsTarget,
  settingsBlocks,
  settingsPlace,
  settingsTargetRoute,
} from "./settingsLayout";
import { SETTINGS_SCREEN_IDS, SETTINGS_SCREEN_TABS, settingsScreenOfPath } from "./settingsScreens";
import {
  SETTINGS_SECTION_IDS_HIDDEN_IN_GENERAL_SETTINGS,
  settingsEditorSections,
  type AdminSettingsSection,
} from "./settingsSections";

const sections = settingsEditorSections(manifest as unknown as AdminSettingsSection[]);
const shown = sections.filter(
  (section) => !SETTINGS_SECTION_IDS_HIDDEN_IN_GENERAL_SETTINGS.has(section.id)
);
const target = (...path: string[]) => resolveSettingsTarget(path, shown);

describe("the places of the settings", () => {
  it("puts every setting of the manifest on a screen on purpose", () => {
    const placed = placeSettings(shown);
    expect(placed.length).toBeGreaterThan(700);
    expect(
      placed.filter(({ place }) => place.group === "other").map(({ field }) => field.key)
    ).toEqual([]);
    for (const { field, place } of placed) {
      expect(SETTINGS_SCREEN_IDS, field.key).toContain(place.screen);
      const tabs = SETTINGS_SCREEN_TABS[place.screen];
      if (tabs) expect(tabs, field.key).toContain(place.tab);
      else expect(place.tab, field.key).toBeUndefined();
    }
  });

  it("keeps a setting nobody placed on the screen of its section", () => {
    expect(settingsPlace("system", { key: "NEW_ONE", label: "" })).toEqual({
      screen: "access",
      tab: "protection",
      group: "other",
    });
    expect(settingsPlace("brand_new", { key: "NEW_ONE", label: "" }).screen).toBe("data");
  });

  it("opens a screen with what an owner looks for first", () => {
    const cards = (screen: "general" | "connection") =>
      settingsBlocks(placeSettings(shown), screen).map(({ group }) => group);
    expect(cards("general")).toEqual(["shop", "cabinet", "maintenance"]);
    expect(cards("connection")).toEqual(["limits", "squads", "grace", "guides", "sharing"]);
  });

  it("keeps which sign-in methods stay wide next to the compact look", () => {
    const placed = placeSettings(shown);
    const compact = placed.find(({ field }) => field.key === "WEBAPP_COMPACT_LOGIN_ENABLED");
    const wide = placed.filter(({ field }) => field.key.endsWith("_LOGIN_WIDE_BUTTON"));
    expect(wide).toHaveLength(7);
    for (const { field, place } of wide) expect(place, field.key).toEqual(compact?.place);
  });

  it("never folds a whole card away", () => {
    const cards = new Map<string, boolean[]>();
    for (const { place } of placeSettings(shown)) {
      const id = `${place.screen}/${place.group}`;
      cards.set(id, [...(cards.get(id) || []), Boolean(place.rare)]);
    }
    for (const [id, rare] of cards) expect(rare.includes(false), id).toBe(true);
  });
});

describe("the addresses of the page", () => {
  it.each([
    [["system", "server_status"], { screen: "support", group: "server-status" }],
    [["system"], { screen: "access", tab: "protection", group: "account-cleanup" }],
    [["general", "telegram"], { screen: "menu", tab: "bot", group: "chat-button" }],
    [["general", "administrators"], { screen: "access", tab: "access", group: "administrators" }],
    [["general", "api-tokens"], { screen: "access", tab: "access", group: "api_tokens" }],
    [["email", "smtp"], { screen: "remnawave", group: "smtp" }],
    [["email", "email_security"], { screen: "access", tab: "protection", group: "brute-force" }],
    [["login_methods", "google"], { screen: "login-methods", group: "method-google" }],
    [
      ["notifications", "torrent_blocker"],
      { screen: "notifications", tab: "clients", group: "torrents" },
    ],
    [["support", "server-status"], { screen: "support", group: "server-status" }],
    [["menu-buttons"], { screen: "menu", tab: "buttons" }],
    [["menu_buttons"], { screen: "menu", tab: "buttons" }],
    [["bot"], { screen: "menu", tab: "bot" }],
    [["journal"], { screen: "notifications", tab: "admins" }],
    [["operation"], { screen: "general", group: "maintenance" }],
    [["protection"], { screen: "access", tab: "protection" }],
    [["email"], { screen: "remnawave", group: "smtp" }],
    [["devices"], { screen: "connection", group: "limits" }],
    [["backups"], { screen: "data", tab: "schedule", group: "backups" }],
    [["migrations", "Remnashop"], { screen: "data", tab: "schedule", group: "migrations" }],
    [["marketing", "partner"], { screen: "programs", tab: "partner" }],
    [["referral"], { screen: "programs", tab: "referral" }],
    [["payments", "balance"], { screen: "payments", tab: "balance", group: "balance" }],
  ])("leads the former address %j to the settings", (path, place) => {
    expect(target(...path)).toEqual({ ...place });
  });

  it("opens a payment system and its step", () => {
    expect(target("payments", "platega", "sbp")).toEqual({
      screen: "payments",
      tab: "providers",
      provider: "Platega",
      step: "sbp",
    });
    expect(target("payments", "cispay-card-recurring")).toMatchObject({ provider: "CisPay" });
  });

  it("reads back every address it writes", () => {
    for (const screen of SETTINGS_SCREEN_IDS) {
      for (const tab of SETTINGS_SCREEN_TABS[screen] || [undefined]) {
        const read = target(...settingsTargetRoute({ screen, tab }));
        expect(read?.screen).toBe(screen);
        if (tab && tab !== SETTINGS_SCREEN_TABS[screen]?.[0]) expect(read?.tab).toBe(tab);
      }
    }
    for (const { id } of paymentProviderGroups(shown))
      expect(target(...settingsTargetRoute({ screen: "payments", provider: id }))?.provider).toBe(
        id
      );
  });

  it("names the screen of an address before the settings are loaded", () => {
    for (const screen of SETTINGS_SCREEN_IDS) expect(settingsScreenOfPath([screen])).toBe(screen);
    expect(settingsScreenOfPath(["menu", "bot"])).toBe("menu");
    expect(settingsScreenOfPath(["bot"])).toBe("menu");
    expect(settingsScreenOfPath(["marketing", "partner"])).toBe("programs");
    expect(settingsScreenOfPath(["journal"])).toBe("notifications");
    expect(settingsScreenOfPath([])).toBeUndefined();
  });

  it("knows nothing of an unknown address", () => {
    expect(target("nowhere")).toBeNull();
    expect(resolveSettingsTarget([], shown)).toBeNull();
  });
});
