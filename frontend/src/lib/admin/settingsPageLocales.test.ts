import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import manifest from "../webapp/settingsManifest.generated.json";
import {
  SETTINGS_SCREEN_GROUPS,
  SETTINGS_SCREEN_IDS,
  SETTINGS_SCREEN_TABS,
  paymentProviderGroups,
  placeSettings,
} from "./settingsLayout";
import { buttonStep, describePaymentProvider } from "./settingsPayments";
import { DURATION_UNITS } from "./settingsDuration";
import {
  SETTINGS_SECTION_IDS_HIDDEN_IN_GENERAL_SETTINGS,
  settingsEditorSections,
  type AdminSettingsSection,
} from "./settingsSections";

// The page builds these keys from ids: a missing one would show the key itself.
const read = (language: string): Record<string, string> =>
  JSON.parse(
    readFileSync(new URL(`../../../../locales/${language}.json`, import.meta.url), "utf8")
  );
const sections = settingsEditorSections(manifest as unknown as AdminSettingsSection[]).filter(
  (section) => !SETTINGS_SECTION_IDS_HIDDEN_IN_GENERAL_SETTINGS.has(section.id)
);
const word = (id: string) => id.replace(/-/g, "_");

describe("words of the settings page", () => {
  it.each(["ru", "en"])("names every screen, tab, card and step in %s", (language) => {
    const locale = read(language);
    const own = /^(provider|method)-/;
    const keys = new Set([
      ...SETTINGS_SCREEN_GROUPS.map((group) => `settings_group_${group.id}`),
      ...SETTINGS_SCREEN_IDS.flatMap((id) => [
        `settings_screen_${word(id)}`,
        `settings_screen_${word(id)}_hint`,
      ]),
      ...Object.values(SETTINGS_SCREEN_TABS).flatMap((tabs) =>
        tabs.map((id) => `settings_tab_${id}`)
      ),
      ...placeSettings(sections)
        .map(({ place }) => place.group)
        .filter(
          (group) => !own.test(group) && !["channels", "rewards", "menu-buttons"].includes(group)
        )
        .map((group) => `settings_block_${word(group)}`),
      ...paymentProviderGroups(sections)
        .map(describePaymentProvider)
        .flatMap((provider) => provider.buttons.map((button) => buttonStep(provider, button)))
        .map((step) => `settings_payment_step_${word(step)}`),
      ...DURATION_UNITS.map(({ id }) => `settings_unit_${id}`),
    ]);
    expect([...keys].filter((key) => !locale[`admin_${key}`])).toEqual([]);
  });

  it("names only settings that exist", () => {
    const known = new Set(
      (manifest as unknown as AdminSettingsSection[]).flatMap((section) =>
        section.fields.map((field) => field.key.toLowerCase())
      )
    );
    const named = Object.keys(read("ru"))
      .filter((key) => key.startsWith("admin_settings_name_"))
      .map((key) => key.slice("admin_settings_name_".length));
    expect(named.length).toBeGreaterThan(100);
    expect(named.filter((key) => !known.has(key))).toEqual([]);
  });
});
