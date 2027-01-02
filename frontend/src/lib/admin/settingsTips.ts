import type { SettingsFieldTools } from "./settingsFieldTools.svelte";

export type SettingsTipId =
  | "maintenance"
  | "no_login"
  | "log_chat"
  | "backups"
  | "antiflood"
  | "name"
  | "logo"
  | "support"
  | "mail"
  | "spare_payment"
  | "reminders"
  | "guides"
  | "referral"
  | "auto_maintenance"
  | "server_status";

/**
 * What the overview of the settings draws attention to. A `problem` keeps customers out right
 * now and cannot be put aside; an `important` tip guards the money and the data of the shop.
 */
export type SettingsTip = {
  id: SettingsTipId;
  weight: "problem" | "important" | "useful";
  /** The setting to lead to, or the address of a screen. */
  setting?: string;
  path?: string[];
};

type Context = {
  tools: Pick<SettingsFieldTools, "effective" | "configured" | "field">;
  /** The ways to sign in and to pay that are switched on. */
  logins: number;
  payments: number;
  /** What the server already reports about by itself: the same is not said twice. */
  reported: ReadonlySet<string>;
};

/** The shop's own name is not given yet: the server ships with this one. */
const DEFAULT_TITLE = "/minishop";

/** What is not set up yet and is worth it, the most important first. */
export function settingsTips({ tools, logins, payments, reported }: Context): SettingsTip[] {
  const known = (key: string) => Boolean(tools.field(key));
  const on = (key: string) => Boolean(tools.effective(key));
  const off = (key: string) => known(key) && !on(key);
  const empty = (key: string) => known(key) && !tools.configured(key);
  const title = String(tools.effective("WEBAPP_TITLE") || "").trim();

  const tips: [boolean, SettingsTip][] = [
    [
      on("MAINTENANCE_MODE_ENABLED"),
      { id: "maintenance", weight: "problem", setting: "MAINTENANCE_MODE_ENABLED" },
    ],
    [logins === 0, { id: "no_login", weight: "problem", path: ["login-methods"] }],
    [empty("LOG_CHAT_ID"), { id: "log_chat", weight: "important", setting: "LOG_CHAT_ID" }],
    [off("BACKUP_ENABLED"), { id: "backups", weight: "important", setting: "BACKUP_ENABLED" }],
    [
      off("TELEGRAM_ANTIFLOOD_ENABLED"),
      { id: "antiflood", weight: "important", setting: "TELEGRAM_ANTIFLOOD_ENABLED" },
    ],
    [
      known("WEBAPP_TITLE") && (!title || title === DEFAULT_TITLE),
      { id: "name", weight: "useful", setting: "WEBAPP_TITLE" },
    ],
    [empty("WEBAPP_LOGO_URL"), { id: "logo", weight: "useful", setting: "WEBAPP_LOGO_URL" }],
    [
      empty("SUPPORT_LINK") && !on("SUPPORT_TICKETS_ENABLED"),
      { id: "support", weight: "useful", setting: "SUPPORT_LINK" },
    ],
    [
      !reported.has("smtp_incomplete") && empty("SMTP_USERNAME") && empty("SMTP_FROM_EMAIL"),
      { id: "mail", weight: "useful", setting: "SMTP_HOST" },
    ],
    [payments === 1, { id: "spare_payment", weight: "useful", path: ["payments"] }],
    [
      off("SUBSCRIPTION_NOTIFICATIONS_ENABLED"),
      { id: "reminders", weight: "useful", path: ["notifications"] },
    ],
    [
      off("SUBSCRIPTION_GUIDES_ENABLED"),
      { id: "guides", weight: "useful", setting: "SUBSCRIPTION_GUIDES_ENABLED" },
    ],
    [
      off("REFERRAL_PROGRAM_ENABLED"),
      { id: "referral", weight: "useful", path: ["programs", "referral"] },
    ],
    [
      off("MAINTENANCE_MODE_AUTO_ENABLED"),
      { id: "auto_maintenance", weight: "useful", setting: "MAINTENANCE_MODE_AUTO_ENABLED" },
    ],
    [
      off("SERVER_STATUS_ENABLED"),
      { id: "server_status", weight: "useful", setting: "SERVER_STATUS_ENABLED" },
    ],
  ];
  return tips.filter(([applies]) => applies).map(([, tip]) => tip);
}
