import { getContext, setContext, type ComponentType, type SvelteComponent } from "svelte";
import * as UiIcons from "$components/ui/icons.js";
import type { AdminSettingField } from "$lib/admin/settingsSections";
import type { SettingsFieldTools } from "$lib/admin/settingsFieldTools.svelte";

type DynamicComponent = ComponentType<SvelteComponent<Record<string, unknown>>>;
const KEY = Symbol("settings-page");

type Options = {
  tools: SettingsFieldTools;
  language: () => string;
  showKeys: () => boolean;
  /** The setting the search led to. */
  highlighted: () => string;
  repositoryUrl: () => string;
  openPath: (path: string[]) => void;
  /** Where a setting stands, in words: «Payments / Platega / SBP». */
  pathOf: (key: string) => string;
};

/** What the parts of the Settings page share: the fields, the open cards and the icon picker. */
export function createSettingsPage(options: Options) {
  const { tools } = options;
  let opened = $state<string[]>([]);
  let iconField = $state<AdminSettingField | null>(null);

  function icon(name: unknown): DynamicComponent | null {
    const id = String(name || "").trim();
    return id ? ((UiIcons as Record<string, unknown>)[id] as DynamicComponent) || null : null;
  }

  function iconLabel(field: AdminSettingField): string {
    const { at } = tools;
    const own = String(tools.value(field) || "").trim();
    const name = own || String(field.placeholder || "").trim();
    if (name === "provider-logo") return at("payment_icon_provider");
    if (name.startsWith("/webapp-uploaded-logo/payments/") || name.startsWith("data:image/png;"))
      return at("payment_icon_custom");
    if (!name) return at("settings_icon_empty", {}, "Default icon");
    return own ? name : at("settings_icon_default_value", { icon: name }, `Default: ${name}`);
  }

  return {
    tools,
    get language() {
      return options.language();
    },
    get showKeys() {
      return options.showKeys();
    },
    get highlighted() {
      return options.highlighted();
    },
    get repositoryUrl() {
      return options.repositoryUrl();
    },
    openPath: options.openPath,
    pathOf: options.pathOf,
    icon,
    iconLabel,
    get iconField() {
      return iconField;
    },
    pickIcon(field: AdminSettingField | null) {
      iconField = field;
    },
    isOpen: (id: string) => opened.includes(id),
    open(id: string) {
      if (!opened.includes(id)) opened = [...opened, id];
    },
    toggle(id: string) {
      opened = opened.includes(id) ? opened.filter((item) => item !== id) : [...opened, id];
    },
  };
}
export type SettingsPage = ReturnType<typeof createSettingsPage>;

export const provideSettingsPage = (page: SettingsPage): SettingsPage => setContext(KEY, page);
export const getSettingsPage = (): SettingsPage => getContext<SettingsPage>(KEY);
