import { settingsPathMatches, settingsPathToken } from "./settingsPath";
import type { PaymentProvider } from "./settingsPayments";
import type { SettingsScreenId } from "./settingsScreens";
import type { HealthAlert } from "./stores/healthStore";

type Place = {
  screen: SettingsScreenId;
  setting?: string;
  /** The problem belongs to the screen but is put right in this section of the panel. */
  section?: string;
};

/**
 * Where a problem the server reports is put right: a screen and the setting on it. What only
 * `.env` or the server itself can fix (the bot's token, Redis, the proxy) has no place here.
 */
const PLACES: Record<string, Place> = {
  provider_not_configured: { screen: "payments" },
  provider_webhook_needs_base_url: { screen: "payments" },
  no_payment_methods: { screen: "payments" },
  mini_app_url_missing: { screen: "general", setting: "SUBSCRIPTION_MINI_APP_URL" },
  mini_app_url_not_https: { screen: "general", setting: "SUBSCRIPTION_MINI_APP_URL" },
  smtp_incomplete: { screen: "remnawave", setting: "SMTP_HOST" },
  panel_api_not_configured: { screen: "remnawave", setting: "PANEL_API_URL" },
  panel_api_unreachable: { screen: "remnawave", setting: "PANEL_API_URL" },
  subscription_page_config_invalid: { screen: "connection" },
  family_access_no_places: { screen: "connection", section: "tariffs" },
  backups_dir_not_writable: { screen: "data" },
  data_dir_not_writable: { screen: "data" },
};

/** What the settings report: their own problems and those of the backups kept among them. */
export function concernsSettings(alert: HealthAlert): boolean {
  return (
    alert.sections.some((section) => section === "settings" || section === "backups") &&
    !alert.message_key.startsWith("panel_api_version_")
  );
}

/** The spec the alert is about: `provider_not_configured:platega_sbp`. */
function specOf(alert: HealthAlert): string {
  return alert.message_key.startsWith("provider_") ? String(alert.id).split(":")[1] || "" : "";
}

export function problemScreen(alert: HealthAlert): SettingsScreenId | undefined {
  return PLACES[alert.message_key]?.screen;
}

/** What a button opens: a setting, a screen by its address or a section of the panel. */
export type SettingsDestination = { setting?: string; path?: string[]; section?: string };

/** The address to open and the setting to lead to on it. */
export function problemTarget(
  alert: HealthAlert
): (SettingsDestination & { path: string[] }) | null {
  const place = PLACES[alert.message_key];
  if (!place) return null;
  const spec = specOf(alert);
  if (spec) return { path: ["payments", spec.split("_")[0]] };
  return { path: [place.screen], setting: place.setting, section: place.section };
}

/** A payment system the server cannot take money with: on, but without its keys. */
export function providerBroken(provider: PaymentProvider, alerts: readonly HealthAlert[]): boolean {
  const own = settingsPathToken(provider.id).replace(/-/g, "");
  return alerts.some((alert) => {
    const spec = specOf(alert);
    if (!spec) return false;
    return (
      settingsPathToken(spec).replace(/-/g, "").startsWith(own) ||
      settingsPathMatches(alert.params?.provider, provider.id)
    );
  });
}
