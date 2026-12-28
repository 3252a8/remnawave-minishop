import { describe, expect, it } from "vitest";

import { HERO_VIEWS } from "$lib/theme/hero";
import { HOME_REGISTRY } from "$lib/theme/homeComposition";
import {
  SCREEN_REGISTRIES,
  screenVariants,
  type ComposedScreen,
} from "$lib/theme/screensComposition";
import en from "../../../../locales/en.json";
import ru from "../../../../locales/ru.json";
import {
  hintKey,
  homeBlockKey,
  homeVariantKey,
  screenBlockKey,
  screenPresetKey,
  screenVariantKey,
} from "./themeBlockKeys";
import { SCREEN_PRESETS } from "./themeScreenPresets";

// The keys are put together from the registries, so the guard over literal keys
// (tests/contracts/test_admin_locale_keys.py) does not see them.

const screens = Object.keys(SCREEN_REGISTRIES) as ComposedScreen[];

function screenKeys(screen: ComposedScreen): string[] {
  const blocks: readonly string[] = SCREEN_REGISTRIES[screen].blocks;
  const cards = [
    // One view is no choice: the editor offers none.
    ...blocks.flatMap((type) => {
      const variants = screenVariants(screen, type);
      return variants.length > 1
        ? variants.map((variant) => screenVariantKey(screen, type, variant))
        : [];
    }),
    ...SCREEN_PRESETS[screen].map((preset) => screenPresetKey(screen, preset.id)),
  ];
  return [
    ...blocks.map((type) => screenBlockKey(screen, type)),
    ...cards,
    ...cards.map((key) => hintKey(key)),
  ];
}

function homeKeys(): string[] {
  const variants = Object.entries(HOME_REGISTRY.variants) as [string, readonly string[]][];
  return [
    ...HOME_REGISTRY.blocks.map((type) => homeBlockKey(type)),
    ...variants.flatMap(([type, views]) => views.map((view) => homeVariantKey(type, view))),
    // Of the home's views the hero's alone have a line under the name.
    ...HERO_VIEWS.map((view) => hintKey(homeVariantKey("hero", view))),
  ];
}

describe.each([
  ["ru", ru as Record<string, string>],
  ["en", en as Record<string, string>],
])("the names of blocks and views in %s", (_language, locale) => {
  const untranslated = (keys: string[]) => keys.filter((key) => !locale[`admin_${key}`]?.trim());

  it("has every one of the home screen", () => {
    expect(homeKeys().length).toBeGreaterThan(30);
    expect(untranslated(homeKeys())).toEqual([]);
  });

  it.each(screens)("has every one of «%s», with the lines under them", (screen) => {
    expect(screenKeys(screen).length).toBeGreaterThan(8);
    expect(untranslated(screenKeys(screen))).toEqual([]);
  });
});
