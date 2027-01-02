import {
  findSettingsSubsection,
  groupSectionFields,
  normalizeSettingsPath,
  resolveSettingsPath,
  settingsPathMatches,
  settingsPathToken,
  type AdminSettingField,
  type AdminSettingsSection,
} from "./settingsSections";

/**
 * Where each setting stands on the Settings page. The server groups the manifest by the
 * module that reads a setting; the page groups it by what the owner sets up. A setting
 * nobody placed stays on the screen of its server section, so a new one is never lost.
 */
export const SETTINGS_SCREEN_GROUPS = [
  { id: "shop", screens: ["general", "payments", "login-methods", "connection"] },
  { id: "customers", screens: ["notifications", "support", "programs"] },
  { id: "telegram", screens: ["bot", "menu-buttons", "journal"] },
  { id: "server", screens: ["remnawave", "email", "operation", "protection", "access", "data"] },
] as const;

export type SettingsScreenId = (typeof SETTINGS_SCREEN_GROUPS)[number]["screens"][number];

export const SETTINGS_SCREEN_IDS: readonly SettingsScreenId[] = SETTINGS_SCREEN_GROUPS.flatMap(
  (group) => [...group.screens]
);

/** Tabs of a screen, the first one is open by default. */
export const SETTINGS_SCREEN_TABS: Partial<Record<SettingsScreenId, readonly string[]>> = {
  payments: ["providers", "order", "balance", "common"],
  "login-methods": ["methods", "rewards", "registration"],
  notifications: ["channels", "timing", "torrents"],
  programs: ["referral", "partner"],
};

export type SettingsPlace = {
  screen: SettingsScreenId;
  tab?: string;
  /** The card of the screen; its heading is `settings_block_<group>`. */
  group: string;
  /** Seldom changed: stays folded under its card. */
  rare?: boolean;
};
export type PlacedSetting = { field: AdminSettingField; place: SettingsPlace };

const SECTION_SCREENS: Record<string, SettingsScreenId> = {
  general: "general",
  appearance: "general",
  login_methods: "login-methods",
  menu_buttons: "menu-buttons",
  remnawave: "remnawave",
  payments: "payments",
  notifications: "notifications",
  email: "email",
  support: "support",
  backups: "data",
  subscription_guides: "connection",
  devices: "connection",
  system: "protection",
  migrations: "data",
};

const place = (
  screen: SettingsScreenId,
  group: string,
  rare = false,
  tab?: string
): SettingsPlace => ({ screen, group, ...(rare ? { rare } : {}), ...(tab ? { tab } : {}) });

const BOT_START = new Set([
  "DISABLE_WELCOME_MESSAGE",
  "START_COMMAND_DESCRIPTION",
  "TELEGRAM_BOT_MENU_DISABLED",
  "TELEGRAM_SUBSCRIPTION_WIDGET_ENABLED",
]);
const CABINET = new Set([
  "SUBSCRIPTION_MINI_APP_URL",
  "WEBAPP_ENABLED",
  "WEBAPP_PRIMARY_COLOR",
  "WEBAPP_ADMIN_ON_START",
  "WEBAPP_SESSION_TTL_SECONDS",
]);
const PAYMENT_BLOCKS: Record<string, [tab: string, group: string]> = {
  checkout: ["common", "checkout"],
  payment_button_order: ["order", "order"],
  balance: ["balance", "balance"],
  subscription_days: ["balance", "subscription-days"],
};

function generalPlace(field: AdminSettingField): SettingsPlace {
  const { key } = field;
  if (key.startsWith("MAINTENANCE_")) return place("operation", "maintenance");
  if (key.startsWith("REQUIRED_CHANNEL")) return place("bot", "channel", key.includes("_TTL_"));
  if (key.startsWith("TELEGRAM_CHAT_MENU")) return place("bot", "chat-button");
  if (BOT_START.has(key)) return place("bot", "start");
  if (key.startsWith("ADMIN_BROADCAST")) return place("bot", "broadcasts");
  if (key === "USER_TRAFFIC_STRATEGY") return place("connection", "limits");
  if (key.startsWith("FAMILY_ACCESS_"))
    return place("connection", "sharing", key.endsWith("_DAYS"));
  if (key === "REGISTRATION_INVITE_ONLY_ENABLED")
    return place("login-methods", "registration", false, "registration");
  if (CABINET.has(key)) return place("general", "cabinet", key === "WEBAPP_PRIMARY_COLOR");
  return place("general", "shop");
}

function loginPlace(field: AdminSettingField): SettingsPlace {
  if (field.key.startsWith("LINK_REWARD_"))
    return place("login-methods", "rewards", false, "rewards");
  const rare = /REQUEST_ACCESS|_TTL_|_ORIGINS|_RP_/.test(field.key);
  return place("login-methods", `method-${field.subsection || "email"}`, rare, "methods");
}

function notificationPlace(field: AdminSettingField): SettingsPlace {
  const { key, subsection } = field;
  if (key.startsWith("LOG_")) {
    return place("journal", "journal", key === "LOG_LEVEL" || key === "LOG_DEBUG_THREAD_ID");
  }
  if (subsection === "torrent_blocker")
    return place("notifications", "torrents", false, "torrents");
  if (key.startsWith("SUBSCRIPTION_NOTIFY_"))
    return place("notifications", "timing", false, "timing");
  return place("notifications", "channels", false, "channels");
}

function systemPlace(field: AdminSettingField): SettingsPlace {
  const { key, subsection } = field;
  if (subsection === "server_status")
    return place("operation", "server-status", /_TTL_|_TIMEOUT_/.test(key));
  if (subsection === "telegram_antiflood")
    return place("protection", "antiflood", !/_ENABLED$|NON_PRIVATE/.test(key));
  if (subsection === "email_anti_abuse") return place("protection", "disposable-email");
  if (subsection === "account_cleanup") return place("protection", "account-cleanup");
  if (key === "TELEMETRY_ENABLED") return place("data", "telemetry");
  return place("protection", "other");
}

function supportPlace(field: AdminSettingField): SettingsPlace {
  if (/_ADMIN_/.test(field.key)) return place("support", "admin-notices");
  return place("support", field.key === "SUPPORT_TICKETS_ENABLED" ? "tickets" : "ticket-limits");
}

export function settingsPlace(sectionId: string, field: AdminSettingField): SettingsPlace {
  const { key, subsection } = field;
  switch (sectionId) {
    case "general":
    case "appearance":
      return generalPlace(field);
    case "login_methods":
      return loginPlace(field);
    case "menu_buttons":
      return place("menu-buttons", "menu-buttons");
    case "remnawave":
      if (subsection === "subscription_grace") return place("remnawave", "grace");
      if (key.includes("SQUAD")) return place("remnawave", "squads");
      return place("remnawave", "panel", /_TIMEOUT_|_COOKIE/.test(key));
    case "payments": {
      const block = PAYMENT_BLOCKS[subsection || ""];
      if (block) return place("payments", block[1], key.includes("_TIMEOUT_"), block[0]);
      return place("payments", `provider-${subsection || "other"}`, false, "providers");
    }
    case "notifications":
      return notificationPlace(field);
    case "email":
      if (subsection === "smtp") return place("email", "smtp", /_TIMEOUT|_PORTS/.test(key));
      if (subsection === "email_security") return place("protection", "brute-force");
      return place("login-methods", "method-email", true, "methods");
    case "support":
      return supportPlace(field);
    case "backups":
      return place("data", "backups");
    case "migrations":
      return place("data", "migrations");
    case "subscription_guides":
      return place("connection", "guides", /_PATH$|_JSON/.test(key));
    case "devices":
      return place("connection", "limits");
    case "system":
      return systemPlace(field);
    default:
      return place(SECTION_SCREENS[sectionId] || "data", "other");
  }
}

export function placeSettings(sections: readonly AdminSettingsSection[]): PlacedSetting[] {
  return sections.flatMap((section) =>
    section.fields.map((field) => ({ field, place: settingsPlace(section.id, field) }))
  );
}

/** The cards of a screen in the order their first settings come. */
export function settingsBlocks(
  placed: readonly PlacedSetting[],
  screen: SettingsScreenId,
  tab?: string
): { group: string; fields: AdminSettingField[]; rare: AdminSettingField[] }[] {
  const blocks = new Map<
    string,
    { group: string; fields: AdminSettingField[]; rare: AdminSettingField[] }
  >();
  for (const { field, place: at } of placed) {
    if (at.screen !== screen || (tab && at.tab !== tab)) continue;
    let block = blocks.get(at.group);
    if (!block) blocks.set(at.group, (block = { group: at.group, fields: [], rare: [] }));
    (at.rare ? block.rare : block.fields).push(field);
  }
  return [...blocks.values()];
}

export type SettingsTarget = {
  screen: SettingsScreenId;
  tab?: string;
  /** A payment system opened in its own editor, and the step in it. */
  provider?: string;
  step?: string;
  /** The card to scroll to: the old address named a group of a section. */
  group?: string;
};

/** Blocks without settings of the manifest: accounts and tokens have contracts of their own. */
const ACCESS_BLOCKS = ["administrators", "api_tokens"];

function screenOf(token: string): SettingsScreenId | undefined {
  return SETTINGS_SCREEN_IDS.find((id) => settingsPathMatches(token, id));
}

/**
 * Reads an address of the page. Links to the former sections (`/settings/system/server_status`,
 * `/settings/general/api-tokens`, `/settings/marketing/partner`) stand in guides, bookmarks and
 * messages of the bot, so each still leads to where its settings are now.
 */
export function resolveSettingsTarget(
  path: unknown,
  sections: AdminSettingsSection[]
): SettingsTarget | null {
  const [first, second, third] = normalizeSettingsPath(path);
  if (!first) return null;
  const program = settingsPathToken(first) === "marketing" ? second : first;
  for (const tab of ["referral", "partner"]) {
    if (settingsPathMatches(program, tab)) return { screen: "programs", tab };
  }
  const access = ACCESS_BLOCKS.find((id) => settingsPathMatches(second, id));
  if (access && ["general", "access"].includes(settingsPathToken(first)))
    return { screen: "access", group: access };

  const section = sections.find((item) => settingsPathMatches(first, item.id));
  const group = section && second ? findSettingsSubsection(section, second) : undefined;
  if (section && group) {
    const at = settingsPlace(section.id, group.fields[0]);
    if (at.screen === "payments" && at.tab === "providers")
      return { screen: "payments", tab: "providers", provider: group.id, step: third };
    return { screen: at.screen, tab: at.tab, group: at.group };
  }
  const screen = screenOf(first);
  if (screen) {
    const tab = SETTINGS_SCREEN_TABS[screen]?.find((id) => settingsPathMatches(second, id));
    return { screen, ...(tab ? { tab } : {}) };
  }
  const legacy = resolveSettingsPath([first], sections)?.section;
  if (!legacy?.fields.length) return null;
  const at = settingsPlace(legacy.id, legacy.fields[0]);
  return { screen: at.screen, tab: at.tab, group: at.group };
}

export function settingsTargetRoute(target: SettingsTarget): string[] {
  if (target.provider) {
    return ["payments", target.provider, target.step]
      .filter((part): part is string => Boolean(part))
      .map((part) => settingsPathToken(part));
  }
  const tabs = SETTINGS_SCREEN_TABS[target.screen];
  const tab = target.tab && tabs && target.tab !== tabs[0] ? target.tab : "";
  return tab ? [target.screen, tab] : [target.screen];
}

/** The payment systems of the manifest, each with its settings. */
export function paymentProviderGroups(sections: readonly AdminSettingsSection[]) {
  const payments = sections.find((section) => section.id === "payments");
  return payments
    ? groupSectionFields(payments).filter(
        (group) => settingsPlace("payments", group.fields[0]).tab === "providers"
      )
    : [];
}
