import { createContext } from "svelte";
import { iconByName } from "$components/ui/iconSet";
import { isOwnPaymentIcon } from "$lib/webapp/paymentIconImage";
import type { MenuButtonPlace } from "$lib/admin/menuButtons";
import type { PaymentButtonPlace } from "$lib/admin/settingsPayments";
import type { SettingsDestination } from "$lib/admin/settingsProblems";
import type { AdminSettingField } from "$lib/admin/settingsSections";
import type { TranslationLanguage } from "$lib/admin/stores/translationsStore";
import type { SettingsFieldTools } from "$lib/admin/settingsFieldTools.svelte";
import type { Translate } from "$lib/webapp/types";
import type { PaymentPlace } from "./paymentWords";

type Options = {
  tools: SettingsFieldTools;
  /** The words of the customer's app: the preview speaks them. */
  t: () => Translate;
  language: () => string;
  showKeys: () => boolean;
  /** The setting the search led to. */
  highlighted: () => string;
  /** The languages the shop has texts in. */
  languages: () => readonly TranslationLanguage[];
  repositoryUrl: () => string;
  openPath: (path: string[]) => void;
  openSection: (section: string) => void;
  /** Leads to a setting wherever it stands. */
  jump: (key: string) => void;
  /** Whose a payment button of the shop's order is and where it is set up. */
  paymentButton: (id: string) => PaymentButtonPlace | undefined;
  /** Where a setting stands, in words: «Payments / Platega / SBP». */
  pathOf: (key: string) => string;
};

/** What the parts of the Settings page share: the fields, the open cards and the icon picker. */
export function createSettingsPage(options: Options) {
  const { tools } = options;
  let opened = $state<string[]>([]);
  let iconField = $state<AdminSettingField | null>(null);
  let wordsLanguage = $state("");
  let wordsPlace = $state<PaymentPlace>("webapp");
  let menuPlace = $state<MenuButtonPlace>("bot");

  function iconLabel(field: AdminSettingField): string {
    const { at } = tools;
    const own = String(tools.value(field) || "").trim();
    const name = own || String(field.placeholder || "").trim();
    if (name === "provider-logo") return at("payment_icon_provider");
    if (isOwnPaymentIcon(name)) return at("payment_icon_custom");
    if (!name) return at("settings_icon_empty", {}, "Default icon");
    return own ? name : at("settings_icon_default_value", { icon: name }, `Default: ${name}`);
  }

  return {
    tools,
    get t() {
      return options.t();
    },
    get language() {
      return options.language();
    },
    get languages() {
      return options.languages();
    },
    /** Whose words the payment buttons are edited and previewed in: the panel's at first. */
    get wordsLanguage(): string {
      return wordsLanguage || (options.language().toLowerCase().startsWith("en") ? "en" : "ru");
    },
    set wordsLanguage(code: string) {
      wordsLanguage = code;
    },
    /** The buttons in the shop's cabinet or in the bot: the list and the preview show one. */
    get wordsPlace(): PaymentPlace {
      return wordsPlace;
    },
    set wordsPlace(place: PaymentPlace) {
      wordsPlace = place;
    },
    /** Where the preview shows the shop's own buttons. */
    get menuPlace(): MenuButtonPlace {
      return menuPlace;
    },
    set menuPlace(place: MenuButtonPlace) {
      menuPlace = place;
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
    /** Where a problem is put right or a tip is followed. */
    go({ section, setting, path }: SettingsDestination) {
      if (section) options.openSection(section);
      else if (setting) options.jump(setting);
      else if (path) options.openPath(path);
    },
    paymentButton: options.paymentButton,
    pathOf: options.pathOf,
    icon: iconByName,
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

export const [getSettingsPage, provideSettingsPage] = createContext<SettingsPage>();
