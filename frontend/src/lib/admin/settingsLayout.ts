import {
  findSettingsSubsection,
  groupSectionFields,
  resolveSettingsPath,
  type AdminSettingField,
  type AdminSettingsSection,
} from "./settingsSections";
import { normalizeSettingsPath, settingsPathMatches, settingsPathToken } from "./settingsPath";
import {
  SETTINGS_SCREEN_TABS,
  settingsProgram,
  settingsScreenSpot,
  type SettingsScreenId,
  type SettingsSpot,
} from "./settingsScreens";

/**
 * Where each setting stands on the Settings page. The server groups the manifest by the
 * module that reads a setting; the page groups it by what the owner sets up. A setting
 * nobody placed stays on the screen of its server section, so a new one is never lost.
 */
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
  menu_buttons: "menu",
  remnawave: "remnawave",
  payments: "payments",
  notifications: "notifications",
  email: "remnawave",
  support: "support",
  backups: "data",
  subscription_guides: "connection",
  devices: "connection",
  system: "access",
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
  checkout: ["balance", "checkout"],
  payment_button_order: ["order", "order"],
  balance: ["balance", "balance"],
  subscription_days: ["balance", "subscription-days"],
};

function generalPlace(field: AdminSettingField): SettingsPlace {
  const { key } = field;
  if (key.startsWith("MAINTENANCE_")) return place("general", "maintenance");
  if (key.startsWith("REQUIRED_CHANNEL"))
    return place("menu", "channel", key.includes("_TTL_"), "bot");
  if (key.startsWith("TELEGRAM_CHAT_MENU")) return place("menu", "chat-button", false, "bot");
  if (BOT_START.has(key)) return place("menu", "start", false, "bot");
  if (key.startsWith("ADMIN_BROADCAST"))
    return place("notifications", "channels", false, "clients");
  if (key === "USER_TRAFFIC_STRATEGY") return place("connection", "limits");
  if (key.startsWith("FAMILY_ACCESS_"))
    return place("connection", "sharing", key.endsWith("_DAYS"));
  if (key === "REGISTRATION_INVITE_ONLY_ENABLED") return place("login-methods", "registration");
  if (CABINET.has(key)) return place("general", "cabinet", key === "WEBAPP_PRIMARY_COLOR");
  return place("general", "shop");
}

function loginPlace(field: AdminSettingField): SettingsPlace {
  // The compact look and what stays wide in it are one choice about one screen.
  if (/^WEBAPP_COMPACT_LOGIN_ENABLED$|_LOGIN_WIDE_BUTTON$/.test(field.key))
    return place("login-methods", "registration");
  if (field.key.startsWith("LINK_REWARD_")) return place("login-methods", "rewards");
  const rare = /REQUEST_ACCESS|_TTL_|_ORIGINS|_RP_/.test(field.key);
  return place("login-methods", `method-${field.subsection || "email"}`, rare);
}

function notificationPlace(field: AdminSettingField): SettingsPlace {
  const { key, subsection } = field;
  if (key.startsWith("LOG_")) {
    const rare = key === "LOG_LEVEL" || key === "LOG_DEBUG_THREAD_ID";
    return place("notifications", "journal", rare, "admins");
  }
  const group =
    subsection === "torrent_blocker"
      ? "torrents"
      : key.startsWith("SUBSCRIPTION_NOTIFY_")
        ? "timing"
        : "channels";
  return place("notifications", group, false, "clients");
}

function systemPlace(field: AdminSettingField): SettingsPlace {
  const { key, subsection } = field;
  const guard = (group: string, rare = false) => place("access", group, rare, "protection");
  if (subsection === "server_status")
    return place("support", "server-status", /_TTL_|_TIMEOUT_/.test(key));
  if (subsection === "telegram_antiflood")
    return guard("antiflood", !/_ENABLED$|NON_PRIVATE/.test(key));
  if (subsection === "email_anti_abuse") return guard("disposable-email");
  if (subsection === "account_cleanup") return guard("account-cleanup");
  if (key === "TELEMETRY_ENABLED") return place("data", "telemetry", false, "schedule");
  return guard("other");
}

function supportPlace(field: AdminSettingField): SettingsPlace {
  if (/_ADMIN_/.test(field.key)) return place("notifications", "admin-notices", false, "admins");
  return place("support", "tickets");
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
      return place("menu", "menu-buttons", false, "buttons");
    case "remnawave":
      if (subsection === "subscription_grace") return place("connection", "grace");
      if (key.includes("SQUAD")) return place("connection", "squads");
      return place("remnawave", "panel", /_TIMEOUT_|_COOKIE/.test(key));
    case "payments": {
      const block = PAYMENT_BLOCKS[subsection || ""];
      if (block) return place("payments", block[1], key.includes("_TIMEOUT_"), block[0]);
      return place("payments", `provider-${subsection || "other"}`, false, "providers");
    }
    case "notifications":
      return notificationPlace(field);
    case "email":
      if (subsection === "smtp") return place("remnawave", "smtp", /_TIMEOUT|_PORTS/.test(key));
      if (subsection === "email_security")
        return place("access", "brute-force", false, "protection");
      return place("login-methods", "method-email", true);
    case "support":
      return supportPlace(field);
    case "backups":
    case "migrations":
      return place("data", sectionId, false, "schedule");
    case "subscription_guides":
      return place("connection", "guides", /_PATH$|_JSON/.test(key));
    case "devices":
      return place("connection", "limits");
    case "system":
      return systemPlace(field);
    default: {
      // A section the page does not know keeps its settings: the last tab of its screen has them.
      const screen = SECTION_SCREENS[sectionId] || "data";
      return place(screen, "other", false, SETTINGS_SCREEN_TABS[screen]?.at(-1));
    }
  }
}

export function placeSettings(sections: readonly AdminSettingsSection[]): PlacedSetting[] {
  return sections.flatMap((section) =>
    section.fields.map((field) => ({ field, place: settingsPlace(section.id, field) }))
  );
}

/** What an owner looks for first stands first; the rest keep the order of the manifest. */
const CARD_ORDER = ["shop", "cabinet", "maintenance", "limits", "squads", "grace", "guides"];
const cardRank = (group: string) => CARD_ORDER.indexOf(group) >>> 0;

/** The cards of a screen, each with its settings in the order of the manifest. */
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
  return [...blocks.values()].sort((a, b) => cardRank(a.group) - cardRank(b.group));
}

export type SettingsTarget = SettingsSpot & {
  /** A payment system opened in its own editor, and the step in it. */
  provider?: string;
  step?: string;
};

/** Blocks without settings of the manifest: accounts and tokens have contracts of their own. */
const ACCESS_BLOCKS = ["administrators", "api_tokens"];

const spot = ({ screen, tab, group }: SettingsPlace): SettingsTarget => ({
  screen,
  ...(tab ? { tab } : {}),
  group,
});

/**
 * Reads an address of the page. Links to the former sections (`/settings/system/server_status`,
 * `/settings/general/api-tokens`, `/settings/marketing/partner`) stand in guides, bookmarks and
 * messages of the bot, so each still leads to where its settings are now.
 */
export function resolveSettingsTarget(
  path: unknown,
  sections: AdminSettingsSection[]
): SettingsTarget | null {
  const segments = normalizeSettingsPath(path);
  const [first, second, third] = segments;
  if (!first) return null;
  const program = settingsProgram(segments);
  if (program) return { screen: "programs", tab: program };
  const access = ACCESS_BLOCKS.find((id) => settingsPathMatches(second, id));
  if (access && ["general", "access"].includes(settingsPathToken(first)))
    return { screen: "access", tab: "access", group: access };

  const section = sections.find((item) => settingsPathMatches(first, item.id));
  const group = section && second ? findSettingsSubsection(section, second) : undefined;
  if (section && group) {
    const at = settingsPlace(section.id, group.fields[0]);
    if (at.screen === "payments" && at.tab === "providers")
      return { screen: "payments", tab: "providers", provider: group.id, step: third };
    return spot(at);
  }
  const named = settingsScreenSpot(first);
  if (named) {
    const tab = SETTINGS_SCREEN_TABS[named.screen]?.find((id) => settingsPathMatches(second, id));
    if (tab) return { screen: named.screen, tab };
    // `/settings/support/server-status`: a card of the screen by its name.
    const card =
      second &&
      placeSettings(sections).find(
        ({ place: at }) => at.screen === named.screen && settingsPathMatches(second, at.group)
      );
    return card ? spot(card.place) : { ...named };
  }
  const legacy = resolveSettingsPath([first], sections)?.section;
  if (!legacy?.fields.length) return null;
  return spot(settingsPlace(legacy.id, legacy.fields[0]));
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
