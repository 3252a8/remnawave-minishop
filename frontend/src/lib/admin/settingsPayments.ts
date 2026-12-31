import {
  settingsPathMatches,
  type AdminSettingField,
  type SettingsSubsection,
} from "./settingsSections";

/**
 * A payment system as its editor shows it: how it is connected, then every button the
 * customer may see, then what reports and receipts need. The manifest repeats the same six
 * labels for each button; here they are one step of the button.
 */
export type PaymentButton = {
  /** `PLATEGA_SBP` of `PLATEGA_SBP_ENABLED` and `PAYMENT_PLATEGA_SBP_WEBAPP_LABEL_RU`. */
  id: string;
  /** Turns this one button on; a system with one button is turned on as a whole. */
  toggle?: AdminSettingField;
  adminOnly?: AdminSettingField;
  labels: Partial<Record<PaymentLabelPart, AdminSettingField>>;
  fields: AdminSettingField[];
};
export type PaymentLabelPart =
  "webapp-ru" | "webapp-en" | "icon" | "telegram-ru" | "telegram-en" | "emoji";
export type PaymentProvider = {
  id: string;
  toggle?: AdminSettingField;
  connection: AdminSettingField[];
  rare: AdminSettingField[];
  buttons: PaymentButton[];
  accounting: AdminSettingField[];
};

const LABEL_PARTS: Record<string, PaymentLabelPart> = {
  WEBAPP_LABEL_RU: "webapp-ru",
  WEBAPP_LABEL_EN: "webapp-en",
  WEBAPP_ICON: "icon",
  TELEGRAM_LABEL_RU: "telegram-ru",
  TELEGRAM_LABEL_EN: "telegram-en",
  TELEGRAM_EMOJI: "emoji",
};
const LABEL = /^PAYMENT_(.+)_((?:WEBAPP|TELEGRAM)_(?:LABEL_RU|LABEL_EN|ICON|EMOJI))$/;
const ADMIN_ONLY = /^(.+)_ADMIN_ONLY_ENABLED$/;
const ACCOUNTING = /REPORTING_FEE|CURRENC|_VAT_|_TAX/;
const RARE =
  /TIMEOUT|BASE_URL|RETURN_URL|FAIL(?:ED)?_URL|SUCCESS_URL|WIDGET_URL|RATE_URL|TRUSTED|VERIFY|LIFETIME|LINK_TTL|TOLERANCE|CACHE|RECONCILE|RECV_WINDOW|PUBLIC_KEY|SANDBOX|TEST_MODE|^PLATEGA_PAYMENT_METHOD$/;

function buttonIds(fields: readonly AdminSettingField[]): string[] {
  const ids = new Set<string>();
  for (const { key } of fields) {
    const id = LABEL.exec(key)?.[1] || ADMIN_ONLY.exec(key)?.[1];
    if (id) ids.add(id);
  }
  return [...ids];
}

/** The longest name wins: `WATA_CRYPTO_API_TOKEN` is of the crypto button, not of Wata. */
function ownerOf(key: string, ids: readonly string[]): string {
  const bare = key.replace(/^PAYMENT_/, "");
  return ids
    .filter((id) => bare.startsWith(`${id}_`))
    .reduce((best, id) => (id.length > best.length ? id : best), "");
}

export function describePaymentProvider(group: SettingsSubsection): PaymentProvider {
  const ids = buttonIds(group.fields);
  const toggle = group.fields.find((field) => /^[A-Z0-9]+_ENABLED$/.test(field.key));
  const provider: PaymentProvider = {
    id: group.id,
    toggle,
    connection: [],
    rare: [],
    accounting: [],
    buttons: ids.map((id) => ({ id, labels: {}, fields: [] })),
  };
  for (const field of group.fields) {
    if (field === toggle) continue;
    const { key } = field;
    const owner = ownerOf(key, ids);
    const button = provider.buttons.find((item) => item.id === owner);
    const label = LABEL.exec(key);
    // The system's own name owns its keys too; only its button's words are of the button.
    const whole = Boolean(owner) && toggle?.key !== `${owner}_ENABLED`;
    if (button && label) button.labels[LABEL_PARTS[label[2]]] = field;
    else if (button && ADMIN_ONLY.test(key)) button.adminOnly = field;
    else if (button && whole && key === `${owner}_ENABLED`) button.toggle = field;
    else if (button && whole) button.fields.push(field);
    else if (ACCOUNTING.test(key)) provider.accounting.push(field);
    else (RARE.test(key) ? provider.rare : provider.connection).push(field);
  }
  return provider;
}

export type SettingReader = (field: AdminSettingField) => unknown;

/** Who meets a button: the server keeps it as two switches, of which one may be on. */
export type PaymentAudience = "all" | "admins" | "none";

const prefixOf = (provider: PaymentProvider): string =>
  provider.toggle?.key.replace(/_ENABLED$/, "") || provider.id.toUpperCase();

/**
 * YooKassa names the buttons to show in one setting (`sbp, bank_card, other`) instead of a
 * switch for each; nothing chosen is its common button.
 */
function chosenInList(
  provider: PaymentProvider,
  button: PaymentButton,
  value: SettingReader
): boolean {
  const prefix = prefixOf(provider);
  const list = provider.connection.find((field) => field.key === `${prefix}_PAYMENT_METHODS`);
  if (!list) return true;
  const chosen = String(value(list) || "other")
    .toLowerCase()
    .split(",")
    .map((item) => item.trim());
  return chosen.includes(
    button.id === prefix ? "other" : button.id.slice(prefix.length + 1).toLowerCase()
  );
}

/** Only for administrators: a button of a shared account follows the account's own switch. */
export function adminOnlyOf(
  provider: PaymentProvider,
  button: PaymentButton
): AdminSettingField | undefined {
  const main = provider.buttons.find((item) => item.id === prefixOf(provider));
  return button.adminOnly ?? (button.toggle ? undefined : main?.adminOnly);
}

export function buttonAudience(
  provider: PaymentProvider,
  button: PaymentButton,
  value: SettingReader
): PaymentAudience {
  if (!chosenInList(provider, button, value)) return "none";
  const account = provider.toggle ? Boolean(value(provider.toggle)) : true;
  const own = button.toggle ? Boolean(value(button.toggle)) : Boolean(provider.toggle);
  if (account && own) return "all";
  const adminOnly = adminOnlyOf(provider, button);
  return adminOnly && value(adminOnly) ? "admins" : "none";
}

/** In use: on as a whole, or with a button only administrators meet. */
export function providerEnabled(provider: PaymentProvider, value: SettingReader): boolean {
  if (provider.toggle && value(provider.toggle)) return true;
  return provider.buttons.some((button) => buttonAudience(provider, button, value) !== "none");
}

/** Steps of the editor as the address names them: `/payments/platega/sbp`. */
export function buttonStep(provider: PaymentProvider, button: PaymentButton): string {
  const prefix = prefixOf(provider);
  const own = button.id.startsWith(`${prefix}_`) ? button.id.slice(prefix.length + 1) : "";
  return (own || "button").toLowerCase().replace(/_/g, "-");
}

/** The system a button of the shop's order belongs to and where it is set up. */
export type PaymentButtonPlace = { provider: PaymentProvider; path: string[] };

/**
 * Finds the system of a button by its id. A button without words of its own (`rollypay`) leads to
 * its system as a whole; one of a system without settings is not found.
 */
export function paymentButtonPlace(
  providers: readonly PaymentProvider[],
  id: string
): PaymentButtonPlace | undefined {
  for (const provider of providers) {
    const button = provider.buttons.find((item) => item.id.toLowerCase() === id);
    if (button) return { provider, path: ["payments", provider.id, buttonStep(provider, button)] };
  }
  const owner = providers.find((provider) => id === prefixOf(provider).toLowerCase());
  return owner && { provider: owner, path: ["payments", owner.id] };
}

/** Names of steps the former page had for the same settings. */
const STEP_ALIASES: Record<string, string[]> = {
  card: ["bank-card", "fiat"],
  "bank-card": ["card"],
  subscription: ["recurring"],
  international: ["international-cards"],
  "all-methods": ["all", "chooser"],
  button: ["fiat", "card", "sbp", "one-off"],
};

export function resolveProviderStep(provider: PaymentProvider, step: string | undefined): string {
  if (!step) return "connection";
  const steps = provider.buttons.map((button) => buttonStep(provider, button));
  const own = step.replace(new RegExp(`^${provider.id}[-_]?`, "i"), "");
  const found =
    steps.find((id) => settingsPathMatches(own, id)) ||
    steps.find((id) => (STEP_ALIASES[id] || []).some((alias) => settingsPathMatches(own, alias)));
  if (found) return found;
  return settingsPathMatches(own, "accounting") && provider.accounting.length
    ? "accounting"
    : "connection";
}

/** The step a setting stands on: the search opens it. */
export function providerStepOf(provider: PaymentProvider, key: string): string {
  if (provider.accounting.some((field) => field.key === key)) return "accounting";
  const button = provider.buttons.find((item) =>
    [item.toggle, item.adminOnly, ...item.fields, ...Object.values(item.labels)].some(
      (field) => field?.key === key
    )
  );
  return button ? buttonStep(provider, button) : "connection";
}
