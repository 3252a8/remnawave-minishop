import type { SettingsSavedPayload, SettingsStore } from "$lib/admin/stores/settingsStore";
import type { TelegramEmojiApi } from "$lib/telegramEmoji/api";
import { clearMenuDrafts } from "$lib/telegramEmoji/menuDraft";
import type { MenuAppearance } from "$lib/telegramEmoji/types";

const APPEARANCE_KEY = "TELEGRAM_MENU_APPEARANCE_JSON";
const OWN_BUTTONS_KEY = "MENU_BUTTONS_JSON";

/** Keep the menu's dedicated save and draft cache aligned with generic settings writes. */
export function createTelegramMenuSettingsAdapter(
  store: Pick<
    SettingsStore,
    "registerSavedListener" | "setFieldValue" | "registerExtraSaver" | "reportExtraDirty"
  >,
  api: TelegramEmojiApi
) {
  function keySaved(payload: SettingsSavedPayload, key: string): boolean {
    return (
      Object.prototype.hasOwnProperty.call(payload.updates, key) || payload.deletes.includes(key)
    );
  }

  function subscribeSettingsSaved(listener: () => void): () => void {
    return store.registerSavedListener((payload) => {
      if (keySaved(payload, APPEARANCE_KEY)) listener();
    });
  }

  /** The list of buttons changes with the shop's own ones; a look being edited stays. */
  function subscribeOwnButtonsSaved(listener: () => void): () => void {
    return store.registerSavedListener((payload) => {
      if (keySaved(payload, OWN_BUTTONS_KEY)) listener();
    });
  }

  function subscribeDraftInvalidation(): () => void {
    return subscribeSettingsSaved(() => clearMenuDrafts(api));
  }

  function saveAppearance(appearance: MenuAppearance): void {
    store.setFieldValue(APPEARANCE_KEY, JSON.stringify(appearance));
  }

  /** The header Save also saves the appearance draft, through the menu's own API. */
  function registerSaver(saver: () => void | Promise<void>, discard?: () => void): () => void {
    return store.registerExtraSaver(saver, discard);
  }

  function reportDirty(count: number): void {
    store.reportExtraDirty("telegram_menu_appearance", count);
  }

  return {
    api,
    saveAppearance,
    registerSaver,
    reportDirty,
    subscribeSettingsSaved,
    subscribeOwnButtonsSaved,
    subscribeDraftInvalidation,
  };
}
