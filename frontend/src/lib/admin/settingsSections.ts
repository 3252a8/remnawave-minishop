import type { SettingField, SettingsSection } from "./stores/settingsStore";
import { paymentProviderDisplay } from "./paymentTable";

export type SettingsPath = string[];
export type AdminSettingField = SettingField &
  Record<string, unknown> & {
    subsection?: string;
    provider_id?: string;
    provider_info_url?: string;
    provider_label?: string;
    provider_logo_url?: string;
    webhook_path?: string;
    webhook_url?: string;
  };
export type AdminSettingsSection = Omit<SettingsSection, "fields"> & {
  fields: AdminSettingField[];
};
export type SettingsSubsection = {
  id: string;
  label: string | null;
  fields: AdminSettingField[];
  i18nLabelKey?: string | null;
  providerInfo?: GroupProviderInfo;
  webhook?: GroupWebhook;
};
export type SemanticFieldGroup = {
  id: string;
  titleKey: string;
  titleFallback: string;
  descriptionKey: string;
  descriptionFallback: string;
  fields: AdminSettingField[];
};
export type ResolvedSettingsPath = {
  section: AdminSettingsSection;
  group: SettingsSubsection | null;
  fieldGroup: SemanticFieldGroup | null;
  anchorKey: string;
};
export type GroupWebhook = {
  key: string;
  path: string;
  url: string;
  hintI18nKey?: string;
  hintFallback?: string;
  requiresBaseUrl?: boolean;
  baseConfigured?: boolean;
} | null;
export type GroupProviderInfo = {
  id: string;
  label: string;
  infoUrl: string;
  logoUrl: string;
  logoFallback: string;
} | null;

export const SETTINGS_SECTION_IDS_HIDDEN_IN_GENERAL_SETTINGS = new Set(["appearance", "pricing"]);

export function isSettingsLink(field: AdminSettingField): boolean {
  return !field.secret && (field.type === "url" || field.key === "REQUIRED_CHANNEL_LINK");
}

// These fields use the same editor as the Web App title. Theme and checkout
// controls have dedicated editors. Keep the display groups and the index in sync.
const GENERAL_WEBAPP_KEYS = new Set([
  "SUBSCRIPTION_MINI_APP_URL",
  "WEBAPP_ENABLED",
  "WEBAPP_PRIMARY_COLOR",
]);

export function settingsEditorSections(sections: AdminSettingsSection[]): AdminSettingsSection[] {
  const general = sections.find((section) => section.id === "general");
  const controls = sections
    .find((section) => section.id === "appearance")
    ?.fields.filter((field) => GENERAL_WEBAPP_KEYS.has(field.key));
  return sections.map((section) => {
    if (general && controls?.length) {
      if (section === general) return { ...section, fields: [...section.fields, ...controls] };
      if (section.id === "appearance") {
        return {
          ...section,
          fields: section.fields.filter((field) => !GENERAL_WEBAPP_KEYS.has(field.key)),
        };
      }
    }
    if (section.id !== "notifications") return section;
    return {
      ...section,
      fields: section.fields.map((field) =>
        field.key === "TORRENT_BLOCKER_TELEGRAM_NOTIFICATIONS_ENABLED" ||
        field.key === "TORRENT_BLOCKER_EMAIL_NOTIFICATIONS_ENABLED"
          ? { ...field, subsection: "notification_delivery" }
          : field
      ),
    };
  });
}

const PLATEGA_SBP_KEYS = new Set([
  "PLATEGA_SBP_ENABLED",
  "PLATEGA_SBP_ADMIN_ONLY_ENABLED",
  "PLATEGA_SBP_METHOD",
  "PLATEGA_SBP_REPORTING_FEE_PERCENT",
]);
const PLATEGA_CARD_KEYS = new Set([
  "PLATEGA_CARD_ENABLED",
  "PLATEGA_CARD_ADMIN_ONLY_ENABLED",
  "PLATEGA_CARD_METHOD",
  "PLATEGA_CARD_REPORTING_FEE_PERCENT",
]);
const PLATEGA_CRYPTO_KEYS = new Set([
  "PLATEGA_CRYPTO_ENABLED",
  "PLATEGA_CRYPTO_ADMIN_ONLY_ENABLED",
  "PLATEGA_CRYPTO_METHOD",
  "PLATEGA_CRYPTO_REPORTING_FEE_PERCENT",
]);
const PLATEGA_INTERNATIONAL_KEYS = new Set([
  "PLATEGA_INTERNATIONAL_ENABLED",
  "PLATEGA_INTERNATIONAL_ADMIN_ONLY_ENABLED",
  "PLATEGA_INTERNATIONAL_METHOD",
  "PLATEGA_INTERNATIONAL_REPORTING_FEE_PERCENT",
]);
const PLATEGA_ALL_METHODS_KEYS = new Set([
  "PLATEGA_ALL_METHODS_ENABLED",
  "PLATEGA_ALL_METHODS_ADMIN_ONLY_ENABLED",
]);
const PLATEGA_SUBSCRIPTION_KEYS = new Set([
  "PLATEGA_SUBSCRIPTION_ENABLED",
  "PLATEGA_SUBSCRIPTION_ADMIN_ONLY_ENABLED",
  "PLATEGA_SUBSCRIPTION_METHOD",
  "PLATEGA_SUBSCRIPTION_REPORTING_FEE_PERCENT",
]);
const PLATEGA_LEGACY_KEYS = new Set(["PLATEGA_PAYMENT_METHOD"]);
const WATA_FIAT_KEYS = new Set([
  "WATA_ENABLED",
  "WATA_ADMIN_ONLY_ENABLED",
  "WATA_API_TOKEN",
  "WATA_TERMINAL_ID",
  "WATA_TERMINAL_PUBLIC_ID",
  "WATA_RETURN_URL",
  "WATA_FAILED_URL",
  "WATA_LINK_TTL_MINUTES",
  "WATA_SUPPORTED_CURRENCIES",
]);
const WATA_CRYPTO_KEYS = new Set([
  "WATA_CRYPTO_ENABLED",
  "WATA_CRYPTO_ADMIN_ONLY_ENABLED",
  "WATA_CRYPTO_API_TOKEN",
  "WATA_CRYPTO_TERMINAL_ID",
  "WATA_CRYPTO_TERMINAL_PUBLIC_ID",
  "WATA_CRYPTO_RETURN_URL",
  "WATA_CRYPTO_FAILED_URL",
  "WATA_CRYPTO_LINK_TTL_MINUTES",
  "WATA_CRYPTO_SUPPORTED_CURRENCIES",
  "WATA_CRYPTO_REPORTING_FEE_PERCENT",
]);
const WATA_SUBSCRIPTION_KEYS = new Set([
  "WATA_SUBSCRIPTION_ENABLED",
  "WATA_SUBSCRIPTION_ADMIN_ONLY_ENABLED",
  "WATA_SUBSCRIPTION_MAX_PERIODS",
]);
const WATA_WEBHOOK_KEYS = new Set([
  "WATA_WEBHOOK_VERIFY_SIGNATURE",
  "WATA_PUBLIC_KEY",
  "WATA_CRYPTO_PUBLIC_KEY",
  "WATA_TRUSTED_IPS",
]);
const HOSTED_PROVIDER_COMMON_KEYS = new Set([
  "CRYPTOMUS_MERCHANT_ID",
  "CRYPTOMUS_API_KEY",
  "CRYPTOMUS_BASE_URL",
  "CRYPTOMUS_RETURN_URL",
  "CISPAY_SHOP_ID",
  "CISPAY_API_KEY",
  "CISPAY_BASE_URL",
  "CISPAY_RETURN_URL",
  "CISPAY_ALLOW_SANDBOX_PAYMENTS",
]);
const PAYMENT_SUBSECTION_ALIASES = new Map<string, [string, string]>([
  ["cryptomus-recurring", ["cryptomus", "subscription"]],
  ["cispay-card-recurring", ["cispay", "subscription-card"]],
  ["cispay-sbp-recurring", ["cispay", "subscription-sbp"]],
]);
const SEMANTIC_FIELD_GROUP_ORDER: Record<string, number> = {
  yookassa_common: 1,
  yookassa_sbp: 2,
  yookassa_bank_card: 3,
  platega_common: 1,
  platega_sbp: 2,
  platega_card: 3,
  platega_crypto: 4,
  platega_international: 5,
  platega_all_methods: 6,
  platega_subscription: 7,
  platega_legacy: 8,
  wata_common: 1,
  wata_fiat: 2,
  wata_subscription: 3,
  wata_crypto: 4,
  wata_webhook: 5,
  cryptomus_common: 1,
  cryptomus_one_off: 2,
  cryptomus_subscription: 3,
  cispay_common: 1,
  cispay_one_off: 2,
  cispay_subscription_card: 3,
  cispay_subscription_sbp: 4,
};

export function normalizeSettingsPath(path: unknown): SettingsPath {
  const parts = Array.isArray(path) ? path : String(path || "").split("/");
  const normalized = parts
    .map((part) => String(part || "").trim())
    .filter(Boolean)
    .slice(0, 3);
  if (settingsPathToken(normalized[0]) === "payments") {
    const alias = PAYMENT_SUBSECTION_ALIASES.get(settingsPathToken(normalized[1]));
    if (alias) return [normalized[0], ...alias];
  }
  return normalized;
}

export function settingsPathKey(path: unknown): string {
  return normalizeSettingsPath(path)
    .map((part) => settingsPathToken(part))
    .join("/");
}

export function settingsPathToken(value: unknown): string {
  return String(value || "")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .trim()
    .toLowerCase()
    .replace(/&/g, " and ")
    .replace(/[_\s]+/g, "-")
    .replace(/[^a-z0-9-]+/g, "")
    .replace(/-+/g, "-")
    .replace(/^-|-$/g, "");
}

export function compactSettingsPathToken(value: unknown): string {
  return settingsPathToken(value).replace(/-/g, "");
}

export function settingsPathMatches(segment: unknown, value: unknown): boolean {
  const segmentToken = settingsPathToken(segment);
  const valueToken = settingsPathToken(value);
  if (!segmentToken || !valueToken) return false;
  return (
    segmentToken === valueToken ||
    compactSettingsPathToken(segment) === compactSettingsPathToken(value)
  );
}

export function settingsRouteSegment(value: unknown): string {
  return encodeURIComponent(settingsPathToken(value) || String(value || "").trim());
}

export function settingsFieldGroupRouteSegment(
  group: SettingsSubsection | null | undefined,
  fieldGroup: SemanticFieldGroup | null | undefined
): string {
  const groupToken = settingsPathToken(group?.id);
  const fieldGroupToken = settingsPathToken(fieldGroup?.id);
  if (groupToken && fieldGroupToken.startsWith(`${groupToken}-`)) {
    return fieldGroupToken.slice(groupToken.length + 1);
  }
  return fieldGroupToken;
}

export function settingsSectionAnchorKey(sectionId: string): string {
  return `settings-section:${sectionId}`;
}

export function settingsSubsectionAnchorKey(sectionId: string, groupId: string): string {
  return `settings-subsection:${sectionId}:${groupId}`;
}

export function settingsFieldGroupAnchorKey(
  sectionId: string,
  groupId: string,
  fieldGroupId: string
): string {
  return `settings-field-group:${sectionId}:${groupId}:${fieldGroupId}`;
}

export function settingsFieldAnchorKey(fieldKey: string): string {
  return `settings-field:${fieldKey}`;
}

export function settingsSectionRoute(sectionId: string): SettingsPath {
  return [settingsRouteSegment(sectionId)].filter(Boolean);
}

export function settingsSubsectionRoute(sectionId: string, groupId: string): SettingsPath {
  return [settingsRouteSegment(sectionId), settingsRouteSegment(groupId)].filter(Boolean);
}

export function findSettingsSubsection(
  section: AdminSettingsSection,
  segment: unknown
): SettingsSubsection | undefined {
  return groupSectionFields(section).find(
    (group) => group.label && settingsPathMatches(segment, group.id)
  );
}

export function findSettingsFieldGroup(
  section: AdminSettingsSection,
  group: SettingsSubsection,
  segment: unknown
): SemanticFieldGroup | undefined {
  return semanticFieldGroups(section, group).find((fieldGroup) => {
    if (!fieldGroup.titleKey) return false;
    return [
      fieldGroup.id,
      fieldGroup.titleFallback,
      settingsFieldGroupRouteSegment(group, fieldGroup),
    ].some((value) => settingsPathMatches(segment, value));
  });
}

export function resolveSettingsPath(
  path: unknown,
  sections: AdminSettingsSection[]
): ResolvedSettingsPath | null {
  const [sectionSegment, subsectionSegment, fieldGroupSegment] = normalizeSettingsPath(path);
  if (!sectionSegment) return null;
  const section = sections.find((item) => settingsPathMatches(sectionSegment, item.id));
  if (!section) return null;

  let group = null;
  let fieldGroup = null;
  let anchorKey = settingsSectionAnchorKey(section.id);

  if (subsectionSegment) {
    group = findSettingsSubsection(section, subsectionSegment);
    if (group) {
      anchorKey = settingsSubsectionAnchorKey(section.id, group.id);
    }
  }

  if (group && fieldGroupSegment) {
    fieldGroup = findSettingsFieldGroup(section, group, fieldGroupSegment);
    if (fieldGroup) {
      anchorKey = settingsFieldGroupAnchorKey(section.id, group.id, fieldGroup.id);
    }
  }

  return { section, group: group ?? null, fieldGroup: fieldGroup ?? null, anchorKey };
}

export function settingsPathAnchorKey(path: unknown, target: ResolvedSettingsPath | null): string {
  const [sectionSegment, subsectionSegment, fieldGroupSegment] = normalizeSettingsPath(path);
  if (!target?.group || !fieldGroupSegment) return target?.anchorKey || "";
  const sectionToken = settingsPathToken(sectionSegment);
  const subsectionToken = compactSettingsPathToken(subsectionSegment);
  const fieldGroupToken = compactSettingsPathToken(fieldGroupSegment);
  if (sectionToken === "payments" && subsectionToken === "platega") {
    if (fieldGroupToken === "crypto" || fieldGroupToken === "plategacrypto") {
      return settingsFieldGroupAnchorKey("payments", "Platega", "platega_crypto");
    }
    if (
      fieldGroupToken === "international" ||
      fieldGroupToken === "internationalcards" ||
      fieldGroupToken === "plategainternational"
    ) {
      return settingsFieldGroupAnchorKey("payments", "Platega", "platega_international");
    }
    if (
      fieldGroupToken === "all" ||
      fieldGroupToken === "allmethods" ||
      fieldGroupToken === "chooser" ||
      fieldGroupToken === "plategaallmethods"
    ) {
      return settingsFieldGroupAnchorKey("payments", "Platega", "platega_all_methods");
    }
    if (fieldGroupToken === "sbp" || fieldGroupToken === "plategasbp") {
      return settingsFieldGroupAnchorKey("payments", "Platega", "platega_sbp");
    }
    if (
      fieldGroupToken === "card" ||
      fieldGroupToken === "bankcard" ||
      fieldGroupToken === "plategacard"
    ) {
      return settingsFieldGroupAnchorKey("payments", "Platega", "platega_card");
    }
    if (
      fieldGroupToken === "subscription" ||
      fieldGroupToken === "recurring" ||
      fieldGroupToken === "plategasubscription"
    ) {
      return settingsFieldGroupAnchorKey("payments", "Platega", "platega_subscription");
    }
  }
  if (sectionToken === "payments" && subsectionToken === "wata") {
    if (fieldGroupToken === "subscription" || fieldGroupToken === "recurring") {
      return settingsFieldGroupAnchorKey("payments", "Wata", "wata_subscription");
    }
    if (fieldGroupToken === "crypto" || fieldGroupToken === "watacrypto") {
      return settingsFieldGroupAnchorKey("payments", "Wata", "wata_crypto");
    }
    if (
      fieldGroupToken === "card" ||
      fieldGroupToken === "fiat" ||
      fieldGroupToken === "sbp" ||
      fieldGroupToken === "watafiat"
    ) {
      return settingsFieldGroupAnchorKey("payments", "Wata", "wata_fiat");
    }
    if (fieldGroupToken === "webhook" || fieldGroupToken === "webhooks") {
      return settingsFieldGroupAnchorKey("payments", "Wata", "wata_webhook");
    }
  }
  const fieldGroup = findSettingsFieldGroup(target.section, target.group, fieldGroupSegment);
  if (!fieldGroup) return target.anchorKey;
  return settingsFieldGroupAnchorKey(target.section.id, target.group.id, fieldGroup.id);
}

export function arrayValue(value: unknown): string[] {
  return Array.isArray(value) ? value.map(String) : value ? [String(value)] : [];
}

export function normalizeWebhookPath(path: unknown): string {
  const normalized = String(path || "").trim();
  if (!normalized) return "";
  return normalized.startsWith("/") ? normalized : `/${normalized}`;
}

export function webhookUrlForField(field: AdminSettingField): string {
  const explicit = String(field?.webhook_url || "").trim();
  if (explicit) return explicit;
  const path = normalizeWebhookPath(field?.webhook_path);
  if (!path) return "";
  if (field?.webhook_requires_base_url && field?.webhook_base_url_configured === false) {
    return "";
  }
  if (typeof window !== "undefined" && window.location?.origin) {
    return `${window.location.origin}${path}`;
  }
  return path;
}

export function groupWebhook(fields: AdminSettingField[]): GroupWebhook {
  const field = (fields || []).find((item) => item.webhook_path || item.webhook_url);
  if (!field) return null;
  const path = normalizeWebhookPath(field.webhook_path);
  const url = webhookUrlForField(field);
  if (!url && !path) return null;
  return {
    key: `${String(field.provider_id || field.key || "provider")}:${path || url}`,
    path,
    url,
    requiresBaseUrl: Boolean(field.webhook_requires_base_url),
    baseConfigured: field.webhook_base_url_configured !== false,
    hintI18nKey: String(field.webhook_hint_i18n_key || ""),
    hintFallback: String(field.webhook_hint || ""),
  };
}

function providerLogoFallback(label: string): string {
  const words = label
    .replace(/[^\p{L}\p{N}]+/gu, " ")
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (words.length >= 2) {
    return words
      .slice(0, 2)
      .map((word) => word[0])
      .join("")
      .toUpperCase();
  }
  const compact = (words[0] || label).replace(/[^\p{L}\p{N}]+/gu, "");
  return compact.slice(0, 2).toUpperCase() || "P";
}

export function groupProviderInfo(fields: AdminSettingField[]): GroupProviderInfo {
  if (fields.some((field) => field.subsection === "balance")) {
    return {
      id: "user_balance",
      label: "balance",
      infoUrl: "",
      logoUrl: "",
      logoFallback: paymentProviderDisplay("partner_balance").fallbackEmoji,
    };
  }
  const field = (fields || []).find(
    (item) => item.provider_info_url || item.provider_logo_url || item.provider_label
  );
  if (!field) return null;
  const label = String(field.provider_label || field.subsection || field.provider_id || "").trim();
  const infoUrl = String(field.provider_info_url || "").trim();
  const logoUrl = String(field.provider_logo_url || "").trim();
  if (!label || (!infoUrl && !logoUrl)) return null;
  return {
    id: String(field.provider_id || label),
    label,
    infoUrl,
    logoUrl,
    logoFallback: providerLogoFallback(label),
  };
}

export function groupSectionFields(section: AdminSettingsSection): SettingsSubsection[] {
  const groups = new Map<string, SettingsSubsection>();
  for (const field of section.fields || []) {
    const key = field.subsection || "_root";
    if (!groups.has(key)) {
      groups.set(key, {
        id: key,
        label: key === "_root" ? null : key,
        fields: [],
        i18nLabelKey: String(field.i18n_subsection_key || "") || null,
      });
    }
    const group = groups.get(key);
    if (!group) continue;
    group.fields.push(field);
    if (!group.i18nLabelKey && field.i18n_subsection_key) {
      group.i18nLabelKey = String(field.i18n_subsection_key);
    }
  }
  return Array.from(groups.entries()).map(([id, group]) => ({
    id,
    label: id === "_root" ? null : id,
    i18nLabelKey: group.i18nLabelKey,
    providerInfo: groupProviderInfo(group.fields),
    webhook: groupWebhook(group.fields),
    fields: group.fields,
  }));
}

function fieldGroupMeta(
  id: string,
  titleKey: string,
  titleFallback: string,
  descriptionKey = "",
  descriptionFallback = ""
): Omit<SemanticFieldGroup, "fields"> {
  return { id, titleKey, titleFallback, descriptionKey, descriptionFallback };
}

function plategaSemanticGroup(field: AdminSettingField): Omit<SemanticFieldGroup, "fields"> | null {
  const key = String(field?.key || "");
  if (PLATEGA_SBP_KEYS.has(key) || key.startsWith("PAYMENT_PLATEGA_SBP_")) {
    return fieldGroupMeta(
      "platega_sbp",
      "settings_group_platega_sbp",
      "SBP/card button",
      "settings_group_platega_sbp_hint",
      "Visibility, method ID, and labels for the SBP/card payment button."
    );
  }
  if (PLATEGA_CARD_KEYS.has(key) || key.startsWith("PAYMENT_PLATEGA_CARD_")) {
    return fieldGroupMeta(
      "platega_card",
      "settings_group_platega_card",
      "Card payment button",
      "settings_group_platega_card_hint",
      "Visibility, method ID, and labels for the card payment button."
    );
  }
  if (PLATEGA_CRYPTO_KEYS.has(key) || key.startsWith("PAYMENT_PLATEGA_CRYPTO_")) {
    return fieldGroupMeta(
      "platega_crypto",
      "settings_group_platega_crypto",
      "Crypto button",
      "settings_group_platega_crypto_hint",
      "Visibility, method ID, and labels for the crypto payment button."
    );
  }
  if (PLATEGA_INTERNATIONAL_KEYS.has(key) || key.startsWith("PAYMENT_PLATEGA_INTERNATIONAL_")) {
    return fieldGroupMeta(
      "platega_international",
      "settings_group_platega_international",
      "International card button",
      "settings_group_platega_international_hint",
      "Visibility, method ID, and labels for international card payments."
    );
  }
  if (PLATEGA_ALL_METHODS_KEYS.has(key) || key.startsWith("PAYMENT_PLATEGA_ALL_METHODS_")) {
    return fieldGroupMeta(
      "platega_all_methods",
      "settings_group_platega_all_methods",
      "Payment method chooser",
      "settings_group_platega_all_methods_hint",
      "A hosted Platega page where the payer chooses an enabled payment method."
    );
  }
  if (PLATEGA_SUBSCRIPTION_KEYS.has(key) || key.startsWith("PAYMENT_PLATEGA_SUBSCRIPTION_")) {
    return fieldGroupMeta(
      "platega_subscription",
      "settings_group_platega_subscription",
      "Subscription button (recurring)",
      "settings_group_platega_subscription_hint",
      "Recurring SBP mandates charged by Platega every period."
    );
  }
  if (PLATEGA_LEGACY_KEYS.has(key)) {
    return fieldGroupMeta(
      "platega_legacy",
      "settings_group_platega_legacy",
      "Legacy compatibility",
      "settings_group_platega_legacy_hint",
      "Fallback method for old Platega callbacks and deployments."
    );
  }
  return fieldGroupMeta(
    "platega_common",
    "settings_group_platega_common",
    "Common settings",
    "settings_group_platega_common_hint",
    "Shared merchant credentials, redirects, and API endpoint."
  );
}

function wataSemanticGroup(field: AdminSettingField): Omit<SemanticFieldGroup, "fields"> | null {
  const key = String(field?.key || "");
  if (WATA_WEBHOOK_KEYS.has(key)) {
    return fieldGroupMeta(
      "wata_webhook",
      "settings_group_wata_webhook",
      "Webhook verification",
      "settings_group_wata_webhook_hint",
      "Signature, public keys, trusted IPs, and the shared webhook URL."
    );
  }
  if (WATA_CRYPTO_KEYS.has(key) || key.startsWith("PAYMENT_WATA_CRYPTO_")) {
    return fieldGroupMeta(
      "wata_crypto",
      "settings_group_wata_crypto",
      "Crypto terminal",
      "settings_group_wata_crypto_hint",
      "Visibility, credentials, redirects, currencies, and labels for the crypto button."
    );
  }
  if (WATA_SUBSCRIPTION_KEYS.has(key) || key.startsWith("PAYMENT_WATA_SUBSCRIPTION_")) {
    return fieldGroupMeta(
      "wata_subscription",
      "settings_group_wata_subscription",
      "Recurring payments",
      "settings_group_wata_subscription_hint",
      "Provider-managed schedules, period limits, and recurring checkout labels."
    );
  }
  if (WATA_FIAT_KEYS.has(key) || key.startsWith("PAYMENT_WATA_")) {
    return fieldGroupMeta(
      "wata_fiat",
      "settings_group_wata_fiat",
      "Card/SBP terminal",
      "settings_group_wata_fiat_hint",
      "Visibility, credentials, redirects, currencies, and labels for the card/SBP button."
    );
  }
  return fieldGroupMeta(
    "wata_common",
    "settings_group_wata_common",
    "Common settings",
    "settings_group_wata_common_hint",
    "API endpoint shared by all Wata terminal profiles."
  );
}

function hostedProviderSemanticGroup(
  field: AdminSettingField,
  provider: "cryptomus" | "cispay"
): Omit<SemanticFieldGroup, "fields"> {
  const key = field.key;
  const prefix = provider.toUpperCase();
  if (provider === "cispay" && key.startsWith("CISPAY_SUBSCRIPTION_CARD_")) {
    return fieldGroupMeta(
      "cispay_subscription_card",
      "settings_group_provider_card_recurring",
      "Card recurring payments"
    );
  }
  if (provider === "cispay" && key.startsWith("CISPAY_SUBSCRIPTION_SBP_")) {
    return fieldGroupMeta(
      "cispay_subscription_sbp",
      "settings_group_provider_sbp_recurring",
      "SBP recurring payments"
    );
  }
  if (key.startsWith(`${prefix}_SUBSCRIPTION_`)) {
    return fieldGroupMeta(
      `${provider}_subscription`,
      "settings_group_provider_recurring",
      "Recurring payments"
    );
  }
  if (HOSTED_PROVIDER_COMMON_KEYS.has(key)) {
    return fieldGroupMeta(
      `${provider}_common`,
      "settings_group_provider_common",
      "Common settings"
    );
  }
  return fieldGroupMeta(
    `${provider}_one_off`,
    "settings_group_provider_one_off",
    "One-off payments"
  );
}

function semanticFieldGroup(
  section: AdminSettingsSection,
  group: SettingsSubsection,
  field: AdminSettingField
): Omit<SemanticFieldGroup, "fields"> | null {
  if (field.key === "LINK_REWARD_REQUIRES_PAID_SUBSCRIPTION") {
    return fieldGroupMeta(
      "link_reward_timing",
      "settings_group_link_reward_timing",
      "Reward timing for all sign-in methods"
    );
  }
  if (
    section.id === "login_methods" &&
    field.key.startsWith(`LINK_REWARD_${group.id.toUpperCase()}_`)
  ) {
    return fieldGroupMeta(
      "link_reward",
      "settings_group_link_reward",
      "First link reward",
      "settings_group_link_reward_hint",
      "Awarded once when a user adds this sign-in method to an existing account."
    );
  }
  if (section?.id === "payments" && group?.id === "YooKassa") {
    if (
      field.key.startsWith("PAYMENT_YOOKASSA_SBP_") ||
      field.key === "YOOKASSA_SBP_REPORTING_FEE_PERCENT"
    ) {
      return fieldGroupMeta("yookassa_sbp", "settings_group_yookassa_sbp", "SBP button");
    }
    if (
      field.key.startsWith("PAYMENT_YOOKASSA_BANK_CARD_") ||
      field.key === "YOOKASSA_BANK_CARD_REPORTING_FEE_PERCENT"
    ) {
      return fieldGroupMeta(
        "yookassa_bank_card",
        "settings_group_yookassa_bank_card",
        "Bank card button"
      );
    }
    return fieldGroupMeta(
      "yookassa_common",
      "settings_group_yookassa_common",
      "Common settings and method selection"
    );
  }
  if (section?.id === "payments" && group?.id === "Platega") {
    return plategaSemanticGroup(field);
  }
  if (section?.id === "payments" && group?.id === "Wata") {
    return wataSemanticGroup(field);
  }
  if (section?.id === "payments" && group?.id === "Cryptomus") {
    return hostedProviderSemanticGroup(field, "cryptomus");
  }
  if (section?.id === "payments" && group?.id === "CisPay") {
    return hostedProviderSemanticGroup(field, "cispay");
  }
  return null;
}

export function semanticFieldGroups(
  section: AdminSettingsSection,
  group: SettingsSubsection
): SemanticFieldGroup[] {
  const fields = group?.fields || [];
  const result = new Map<string, SemanticFieldGroup>();
  for (const field of fields) {
    const meta = semanticFieldGroup(section, group, field) || fieldGroupMeta("_default", "", "");
    if (!result.has(meta.id)) {
      result.set(meta.id, { ...meta, fields: [] });
    }
    const target = result.get(meta.id);
    if (target) target.fields.push(field);
  }
  return Array.from(result.values()).sort(
    (a, b) => (SEMANTIC_FIELD_GROUP_ORDER[a.id] || 999) - (SEMANTIC_FIELD_GROUP_ORDER[b.id] || 999)
  );
}
