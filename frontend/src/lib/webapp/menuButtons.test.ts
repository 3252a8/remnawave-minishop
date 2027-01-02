import { describe, expect, it } from "vitest";

import { previewMenu } from "./builderPreview.svelte";
import { shownMenuButtons, visibleMenuButtons } from "./menuButtons.js";

describe("menu button visibility", () => {
  const buttons = [
    { id: "everywhere", show_in_telegram_webapp: true, show_in_browser: true },
    { id: "telegram", show_in_telegram_webapp: true, show_in_browser: false },
    { id: "browser", show_in_telegram_webapp: false, show_in_browser: true },
    { id: "hidden", show_in_telegram_webapp: false, show_in_browser: false },
    { id: "legacy" },
  ];

  it("shows only Telegram Mini App buttons in Telegram", () => {
    expect(visibleMenuButtons(buttons, true).map((button) => button.id)).toEqual([
      "everywhere",
      "telegram",
      "legacy",
    ]);
  });

  it("shows only browser buttons outside Telegram", () => {
    expect(visibleMenuButtons(buttons, false).map((button) => button.id)).toEqual([
      "everywhere",
      "browser",
      "legacy",
    ]);
  });

  it("shows the buttons being edited in the preview of the settings", () => {
    const button = {
      id: "draft",
      kind: "external" as const,
      target: "https://example.com",
      icon: "Send",
      label: "Draft",
      show_in_telegram_webapp: true,
      show_in_browser: true,
    };
    expect(shownMenuButtons(undefined, false)).toEqual([]);
    expect(shownMenuButtons([button], false)).toEqual([button]);
    previewMenu.buttons = [];
    expect(shownMenuButtons([button], false)).toEqual([]);
    previewMenu.buttons = null;
  });
});
