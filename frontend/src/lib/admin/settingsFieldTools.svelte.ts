import { moneySymbol } from "./format";
import {
  isSettingsLink,
  type AdminSettingField,
  type SemanticFieldGroup,
  type SettingsSubsection,
} from "./settingsSections";
import type { SettingsStore } from "./stores/settingsStore";

type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
type Options = {
  store: SettingsStore;
  /** Read each time: the language of the panel changes without a reload. */
  at: () => TranslateFn;
  language: () => string;
};

const LINK_MODE = "SUBSCRIPTION_LINK_MODE";

function englishLabel(key: string, original: string | undefined): string {
  if (!key) return original || "";
  const words: Record<string, string> = { id: "ID", url: "URL", api: "API", tg: "TG" };
  return key
    .toLowerCase()
    .split("_")
    .filter(Boolean)
    .map((part) => words[part] || part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

export function adminLocaleKey(key: unknown): string {
  const raw = String(key || "");
  return raw.startsWith("admin_") ? raw.slice("admin_".length) : raw;
}

/**
 * What every row of the Settings page does with a field: its value with the unsaved change,
 * its words and the ways to change it. The page, the editor of a payment system and the
 * tables share one, so a change made in any of them is the same change.
 */
export function createSettingsFieldTools({ store, at, language }: Options) {
  let revealed = $state<string[]>([]);
  const fields = $derived(
    new Map(
      ((store.settingsSections || []) as { fields: AdminSettingField[] }[])
        .flatMap((section) => section.fields)
        .map((field) => [field.key, field] as const)
    )
  );

  const dirty = (key: string) => store.settingsDirty[key];
  const text = (key: unknown, params: Record<string, unknown> = {}, fallback = ""): string =>
    key ? at()(adminLocaleKey(key), params, fallback) : fallback;
  const params = (field: AdminSettingField) => ({
    provider: field.provider_label || field.subsection || field.provider_id || "",
    currency: moneySymbol(field.currency || "RUB"),
  });

  function value(field: AdminSettingField): unknown {
    const change = dirty(field.key);
    const current = change?.deleted ? field.env_value : change ? change.value : field.value;
    return field.key === LINK_MODE ? current === "minishop" : (current ?? "");
  }

  /** A value to show a customer: an emptied setting works as its default. */
  function effective(key: string): unknown {
    const field = fields.get(key);
    if (!field) return "";
    const current = value(field);
    return current === "" ? (field.default ?? "") : current;
  }

  /** A secret is only known to be set; a switch the server does not follow is off. */
  function configured(key: string): boolean {
    const field = fields.get(key);
    if (!field || field.inactive) return false;
    const change = dirty(key);
    if (!field.secret) return Boolean(effective(key));
    if (change?.deleted) return Boolean(field.env_has_value);
    return Boolean(change ? change.value : field.has_value);
  }

  /** The former name: the search still finds a setting by it. */
  function manifestLabel(field: AdminSettingField): string {
    const english = language().toLowerCase().startsWith("en");
    const fallback = english ? englishLabel(field.key, field.label) : field.label;
    return field.i18n_label_key ? text(field.i18n_label_key, params(field), fallback) : fallback;
  }

  function label(field: AdminSettingField): string {
    return at()(`settings_name_${field.key.toLowerCase()}`, params(field), manifestLabel(field));
  }

  function description(field: AdminSettingField): string {
    if (!field.description) return "";
    return field.i18n_description_key
      ? text(field.i18n_description_key, params(field), field.description)
      : field.description;
  }

  function choices(field: AdminSettingField): Array<{ value: string; label: string }> {
    return (field.choices || []).map((choice) => ({
      ...choice,
      label: choice.i18n_label_key ? text(choice.i18n_label_key, {}, choice.label) : choice.label,
    }));
  }

  /** An empty field shows the value it falls back to instead of a blank box. */
  function defaultText(field: AdminSettingField): string {
    const fallback = field.default;
    if (field.secret || field.type === "bool" || fallback == null) return "";
    if (fallback === "" || typeof fallback === "object") return "";
    const choice = choices(field).find((item) => String(item.value) === String(fallback));
    const shown = choice ? choice.label : String(fallback);
    return at()("settings_default_value", { value: shown }, `Default: ${shown}`);
  }

  function placeholder(field: AdminSettingField): string {
    const fallback = field.placeholder || "";
    const own = field.i18n_placeholder_key
      ? text(field.i18n_placeholder_key, params(field), fallback)
      : fallback;
    return own || defaultText(field);
  }

  function secretPlaceholder(field: AdminSettingField): string {
    if (dirty(field.key)?.deleted) return placeholder(field) || "********";
    if (field.has_value) return at()("settings_secret_configured", {}, "Secret is set");
    return placeholder(field) || at()("settings_secret_empty", {}, "Not set");
  }

  const overridden = (field: AdminSettingField) =>
    Boolean(field.overridden) && !dirty(field.key)?.deleted;

  function set(field: AdminSettingField, next: unknown): void {
    store.markDirty(field.key, next);
  }

  function setBool(field: AdminSettingField, checked: boolean): void {
    set(field, field.key === LINK_MODE ? (checked ? "minishop" : "panel") : checked);
    if (checked && field.mutually_exclusive_key)
      store.markDirty(field.mutually_exclusive_key, false);
  }

  function input(field: AdminSettingField): (event: Event) => void {
    return (event) => {
      const node = event.currentTarget as HTMLInputElement | HTMLTextAreaElement | null;
      // Soft wraps make long links readable. Keep the single-line value on paste and Enter.
      if (node && isSettingsLink(field) && /[\r\n]/.test(node.value))
        node.value = node.value.replace(/[\r\n]/g, "");
      set(field, node?.value ?? "");
    };
  }

  async function readJson(field: AdminSettingField, event: Event): Promise<void> {
    const node = event.currentTarget as HTMLInputElement | null;
    const file = node?.files?.[0];
    if (!file) return;
    try {
      set(field, await file.text());
    } finally {
      node.value = "";
    }
  }

  return {
    store,
    get at() {
      return at();
    },
    field: (key: string) => fields.get(key),
    dirty,
    text,
    value,
    textValue: (field: AdminSettingField) => String(value(field) ?? ""),
    inputValue(field: AdminSettingField): string | number {
      const current = value(field);
      return typeof current === "string" || typeof current === "number" ? current : "";
    },
    effective,
    configured,
    label,
    manifestLabel,
    description,
    placeholder,
    secretPlaceholder,
    choices,
    set,
    setBool,
    input,
    readJson,
    overridden,
    /** Where the value shown is from, in the words of «Variables .env». */
    source(field: AdminSettingField): string {
      const change = dirty(field.key);
      return change?.deleted || !(change || overridden(field))
        ? at()("settings_source_short_env", {}, "from .env")
        : at()("settings_source_short_panel", {}, "set in the panel");
    },
    /** Back to what is saved: the change is dropped. */
    undo: (field: AdminSettingField) => store.clearDirty(field.key),
    /** Back to `.env`: the value saved in the panel is dropped on save. */
    reset: (field: AdminSettingField) => store.resetField(field),
    revealed: (key: string) => revealed.includes(key),
    toggleRevealed(key: string) {
      revealed = revealed.includes(key)
        ? revealed.filter((item) => item !== key)
        : [...revealed, key];
    },
    groupTitle: (group: SemanticFieldGroup) =>
      group.titleKey ? at()(group.titleKey, {}, group.titleFallback) : "",
    subsectionTitle: (group: SettingsSubsection) =>
      group.label ? text(group.i18nLabelKey, {}, group.label) || group.label : "",
  };
}
export type SettingsFieldTools = ReturnType<typeof createSettingsFieldTools>;
