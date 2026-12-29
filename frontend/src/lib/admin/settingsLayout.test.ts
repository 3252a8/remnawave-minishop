import { describe, expect, it } from "vitest";
import manifest from "../webapp/settingsManifest.generated.json";
import {
  SETTINGS_SCREEN_IDS,
  SETTINGS_SCREEN_TABS,
  paymentProviderGroups,
  placeSettings,
  resolveSettingsTarget,
  settingsPlace,
  settingsTargetRoute,
} from "./settingsLayout";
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
      screen: "protection",
      group: "other",
    });
    expect(settingsPlace("brand_new", { key: "NEW_ONE", label: "" }).screen).toBe("data");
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
    [["system", "server_status"], { screen: "operation", group: "server-status" }],
    [["system"], { screen: "protection", group: "account-cleanup" }],
    [["general", "telegram"], { screen: "bot", group: "chat-button" }],
    [["general", "administrators"], { screen: "access", group: "administrators" }],
    [["general", "api-tokens"], { screen: "access", group: "api_tokens" }],
    [["email", "smtp"], { screen: "email", group: "smtp" }],
    [["email", "email_security"], { screen: "protection", group: "brute-force" }],
    [
      ["login_methods", "google"],
      { screen: "login-methods", tab: "methods", group: "method-google" },
    ],
    [
      ["notifications", "torrent_blocker"],
      { screen: "notifications", tab: "torrents", group: "torrents" },
    ],
    [["devices"], { screen: "connection", group: "limits" }],
    [["backups"], { screen: "data", group: "backups" }],
    [["migrations", "Remnashop"], { screen: "data", group: "migrations" }],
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

  it("knows nothing of an unknown address", () => {
    expect(target("nowhere")).toBeNull();
    expect(resolveSettingsTarget([], shown)).toBeNull();
  });
});
