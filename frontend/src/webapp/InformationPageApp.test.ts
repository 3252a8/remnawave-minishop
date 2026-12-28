import { render } from "svelte/server";
import { describe, expect, it } from "vitest";

import { computeThemeView } from "$lib/webapp/themeView";
import InformationPageApp from "./InformationPageApp.svelte";

const theme = computeThemeView({
  themePreviewDraft: null,
  themePreviewKey: null,
  data: null,
  user: {},
  screen: "home",
  cfgThemesCatalog: {
    default_theme: "mine",
    themes: [
      {
        key: "mine",
        tokens: { color_scheme: "dark" },
        looks: { background: "media" },
        background_media: { dark: "builtin:wave" },
      },
    ],
  },
  primaryColor: "#00fe7a",
  userThemeModeEnabled: false,
});

const page = () =>
  render(InformationPageApp, {
    props: {
      documentSlug: "rules",
      shellStyle: theme.shellStyle,
      shellLookAttributes: theme.shellLookAttributes,
      themeEntry: theme.effectiveThemeEntry,
      t: (_key: string, _params?: unknown, fallback?: string) => fallback || "",
    },
  }).body;

describe("a document page in a theme", () => {
  it("draws the built-in picture of the background once its file is known", async () => {
    // The page is mounted once, outside any effect: the file comes later than its style.
    expect(theme.shellStyle).not.toContain("--bg-media-dark");
    page();
    await import("$lib/appearance/art/themeArtView");
    await Promise.resolve();
    expect(page()).toMatch(/--bg-media-dark:url\([^)]*\/checkout-art\/screen\/wave-dark\.webp/);
  });
});
