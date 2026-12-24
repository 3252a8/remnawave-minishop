import { reloadsFrontend } from "./saveAppearance";
import type { SettingsSavedPayload, SettingsStore } from "./stores/settingsStore";

type Language = "ru" | "en";
const ENABLED = "SUBSCRIPTION_PURCHASE_DESCRIPTION_ENABLED";
const TEXT: Record<Language, string> = {
  ru: "SUBSCRIPTION_PURCHASE_DESCRIPTION_RU",
  en: "SUBSCRIPTION_PURCHASE_DESCRIPTION_EN",
};
const METHODS = "PAYMENT_METHODS_DISPLAY_MODE";
const VALUE_ANIMATION = "WEBAPP_CHECKOUT_ADDON_VALUE_ANIMATION_ENABLED";
const ADDONS_EXPANDED = "WEBAPP_CHECKOUT_ADDON_EDITOR_EXPANDED_BY_DEFAULT";
const USER_BALANCE = "USER_BALANCE_ENABLED";
const PARTNER_PROGRAM = "PARTNER_PROGRAM_ENABLED";
const PARTNER_BALANCE = "PARTNER_BALANCE_PAYMENT_ENABLED";

/** What a store can change in classic; its template on the server is built from these. */
export const CLASSIC_KEYS: readonly string[] = [METHODS, VALUE_ANIMATION, ADDONS_EXPANDED];
/** Store settings of the template editor: it saves or drops them, no other form does. */
export const CHECKOUT_EDITOR_SETTING_KEYS: readonly string[] = [
  ENABLED,
  TEXT.ru,
  TEXT.en,
  ...CLASSIC_KEYS,
];

/** Whether saved settings change classic's template, which the server builds from them. */
export function changesClassicLayout(payload: SettingsSavedPayload): boolean {
  const keys = [...Object.keys(payload.updates), ...payload.deletes];
  return keys.some((key) => CLASSIC_KEYS.includes(key));
}

function truthy(value: unknown): boolean {
  if (typeof value === "string") {
    return ["1", "true", "yes", "on"].includes(value.trim().toLowerCase());
  }
  return Boolean(value);
}

/**
 * The store settings the template editor changes, read from and written to the
 * shared settings store: the subscription description, one for the bot and every
 * template, and what a store can change in the classic window.
 */
export function createCheckoutStoreSettings(
  settings: SettingsStore,
  onSaved: (payload: SettingsSavedPayload) => void | Promise<void>
) {
  const fields = $derived(
    new Map(
      settings.settingsSections.flatMap((section) =>
        section.fields.map((field) => [field.key, field] as const)
      )
    )
  );
  function value(key: string, fallback: unknown): unknown {
    const dirty = settings.settingsDirty[key];
    const field = fields.get(key);
    if (dirty) return dirty.deleted ? (field?.default ?? fallback) : dirty.value;
    return field?.value ?? fallback;
  }
  function set(key: string, next: unknown) {
    // Back to the saved value: nothing left to save.
    if (fields.get(key)?.value === next) settings.clearDirty(key);
    else settings.markDirty(key, next);
  }
  const changed = (...keys: string[]) => keys.some((key) => Boolean(settings.settingsDirty[key]));

  return {
    keys: {
      enabled: ENABLED,
      text: TEXT,
      methods: METHODS,
      animation: VALUE_ANIMATION,
      sliders: ADDONS_EXPANDED,
    },
    get ready() {
      return fields.has(ENABLED);
    },
    get saving() {
      return settings.settingsSaving;
    },
    get descriptionEnabled() {
      return truthy(value(ENABLED, true));
    },
    setDescriptionEnabled(next: boolean) {
      set(ENABLED, next);
    },
    descriptionText(language: Language) {
      return String(value(TEXT[language], "") ?? "");
    },
    setDescriptionText(language: Language, text: string) {
      set(TEXT[language], text);
    },
    /** What a customer sees in this language; empty when switched off. */
    shownDescription(language: string) {
      if (!truthy(value(ENABLED, true))) return "";
      return String(value(TEXT[language === "en" ? "en" : "ru"], "") ?? "").trim();
    },
    get methodsMode(): "dropdown" | "buttons" {
      return value(METHODS, "dropdown") === "buttons" ? "buttons" : "dropdown";
    },
    setMethodsMode(next: string) {
      set(METHODS, next === "buttons" ? "buttons" : "dropdown");
    },
    /** Classic only: amounts and prices roll to their new value. Templates hold `animate_values`. */
    get valueAnimation() {
      return truthy(value(VALUE_ANIMATION, true));
    },
    setValueAnimation(next: boolean) {
      set(VALUE_ANIMATION, next);
    },
    /** Classic only: add-on sliders start open. Templates set it in their `addons` block. */
    get addonsExpanded() {
      return truthy(value(ADDONS_EXPANDED, false));
    },
    setAddonsExpanded(next: boolean) {
      set(ADDONS_EXPANDED, next);
    },
    /** Something the editor changed here is not saved yet. */
    get dirty() {
      return changed(...CHECKOUT_EDITOR_SETTING_KEYS);
    },
    /** Drops every unsaved change of the editor. */
    reset() {
      for (const key of CHECKOUT_EDITOR_SETTING_KEYS) if (changed(key)) settings.clearDirty(key);
    },
    /** A purchase can be paid from a balance: the customer's own or a partner's. */
    get balancePayment() {
      return (
        truthy(value(USER_BALANCE, false)) ||
        (truthy(value(PARTNER_PROGRAM, false)) && truthy(value(PARTNER_BALANCE, false)))
      );
    },
    /** Saves the editor's settings only: other unsaved changes of the page stay as they are. */
    save() {
      return settings.saveSettings(
        (payload) =>
          onSaved({
            ...payload,
            reloadFrontend: reloadsFrontend([...Object.keys(payload.updates), ...payload.deletes]),
          }),
        { only: CHECKOUT_EDITOR_SETTING_KEYS }
      );
    },
  };
}

export type CheckoutStoreSettings = ReturnType<typeof createCheckoutStoreSettings>;
