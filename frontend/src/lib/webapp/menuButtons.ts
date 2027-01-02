import { previewMenu } from "./builderPreview.svelte";
import type { MenuButtonView } from "./types";

type MenuButtonVisibility = {
  show_in_telegram_webapp?: unknown;
  show_in_browser?: unknown;
};

export function visibleMenuButtons<T extends MenuButtonVisibility>(
  buttons: T[],
  telegramMiniAppContext: boolean
): T[] {
  const visibilityKey = telegramMiniAppContext ? "show_in_telegram_webapp" : "show_in_browser";
  return buttons.filter((button) => button[visibilityKey] !== false);
}

/** The shop's own buttons on the settings screen: the saved ones or those of the preview. */
export function shownMenuButtons(saved: unknown, telegramMiniApp: boolean): MenuButtonView[] {
  return (
    previewMenu.buttons ??
    visibleMenuButtons(Array.isArray(saved) ? (saved as MenuButtonView[]) : [], telegramMiniApp)
  );
}
