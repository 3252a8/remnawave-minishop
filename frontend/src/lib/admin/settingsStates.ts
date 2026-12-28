import type { SettingsScreenId } from "./settingsLayout";
import { providerEnabled, type PaymentProvider } from "./settingsPayments";
import type { SettingsFieldTools } from "./settingsFieldTools.svelte";
import { loginMethods } from "./settingsLogin";
import type { PlacedSetting } from "./settingsLayout";

export type ScreenState = { line: string; tone?: "error" };
type Context = {
  tools: SettingsFieldTools;
  placed: readonly PlacedSetting[];
  providers: readonly PaymentProvider[];
};

const LOG_SWITCHES = /^LOG_(?!LEVEL$|.*_ID$)/;
const CHANNELS = {
  telegram: /_TELEGRAM_ENABLED$|^SUBSCRIPTION_NOTIFICATIONS_ENABLED$/,
  email: /_EMAIL_(NOTIFICATIONS_)?ENABLED$/,
};

/** The line under a screen's name: how things are, before the screen is opened. */
export function screenState(screen: SettingsScreenId, context: Context): ScreenState {
  const { tools, placed, providers } = context;
  const { at } = tools;
  const on = (key: string) => Boolean(tools.effective(key));
  const fields = placed.filter(({ place }) => place.screen === screen).map(({ field }) => field);
  const either = (key: string, yes: string, no: string): ScreenState => ({
    line: at(`settings_state_${on(key) ? yes : no}`),
  });
  switch (screen) {
    case "general":
      return { line: String(tools.effective("WEBAPP_TITLE") || "") };
    case "payments": {
      const count = providers.filter((item) => providerEnabled(item, tools.value)).length;
      return { line: at("settings_state_payments", { count }) };
    }
    case "login-methods": {
      const names = loginMethods(placed)
        .filter((method) => tools.value(method.toggle))
        .map((method) => at(`settings_subsection_${method.id}`, {}, method.id));
      return names.length
        ? { line: names.join(", ") }
        : { line: at("settings_state_no_login"), tone: "error" };
    }
    case "connection":
      return either("SUBSCRIPTION_GUIDES_ENABLED", "guides", "no_guides");
    case "notifications": {
      const has = (channel: RegExp) =>
        fields.some((field) => channel.test(field.key) && Boolean(tools.value(field)));
      const channels = [
        has(CHANNELS.telegram) && "Telegram",
        has(CHANNELS.email) && at("settings_subsection_email", {}, "Email"),
      ].filter(Boolean);
      return { line: channels.length ? channels.join(", ") : at("settings_state_off") };
    }
    case "support":
      return either("SUPPORT_TICKETS_ENABLED", "tickets", "off");
    case "programs": {
      const programs = [
        on("REFERRAL_PROGRAM_ENABLED") && at("settings_tab_referral"),
        on("PARTNER_PROGRAM_ENABLED") && at("settings_tab_partner"),
      ].filter(Boolean);
      return { line: programs.length ? programs.join(", ") : at("settings_state_off") };
    }
    case "bot":
      return {
        line: at(
          `settings_state_${String(tools.effective("REQUIRED_CHANNEL_ID") || "0") === "0" ? "no_channel" : "channel"}`
        ),
      };
    case "menu-buttons": {
      let count = 0;
      try {
        const buttons = JSON.parse(String(tools.effective("MENU_BUTTONS_JSON") || "[]"));
        count = Array.isArray(buttons) ? buttons.length : 0;
      } catch {
        // The editor of the buttons says what is wrong with the saved value.
      }
      return { line: at("settings_state_buttons", { count }) };
    }
    case "journal": {
      const events = fields.filter(
        (field) => field.type === "bool" && LOG_SWITCHES.test(field.key)
      );
      const count = events.filter((field) => tools.value(field)).length;
      return { line: at("settings_state_events", { count, total: events.length }) };
    }
    case "remnawave":
      return tools.configured("PANEL_API_KEY")
        ? { line: at("settings_state_panel_key") }
        : { line: at("settings_state_no_panel_key"), tone: "error" };
    case "email":
      return { line: String(tools.effective("SMTP_HOST") || at("settings_state_not_set")) };
    case "operation":
      return on("MAINTENANCE_MODE_ENABLED")
        ? { line: at("settings_state_closed"), tone: "error" }
        : { line: at("settings_state_open") };
    case "protection":
      return either("TELEGRAM_ANTIFLOOD_ENABLED", "antiflood", "no_antiflood");
    case "access":
      return { line: at("settings_state_access") };
    case "data":
      return either("BACKUP_ENABLED", "backups", "no_backups");
  }
}
