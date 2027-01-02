import type { BuilderPreviewLogin } from "$lib/webapp/builderPreview.svelte";
import type { SettingsFieldTools } from "./settingsFieldTools.svelte";
import type { PlacedSetting } from "./settingsLayout";
import type { AdminSettingField } from "./settingsSections";

export const LOGIN_METHOD_IDS = [
  "telegram",
  "email",
  "google",
  "yandex",
  "discord",
  "passkey",
  "qr",
] as const;
export type LoginMethodId = (typeof LOGIN_METHOD_IDS)[number];
export type LoginMethod = {
  id: LoginMethodId;
  toggle: AdminSettingField;
  fields: AdminSettingField[];
  rare: AdminSettingField[];
};

/** Every way to sign in with the switch that turns it on and the rest of its settings. */
export function loginMethods(placed: readonly PlacedSetting[]): LoginMethod[] {
  return LOGIN_METHOD_IDS.flatMap((id) => {
    const own = placed.filter(({ place }) => place.group === `method-${id}`);
    const toggle = own.find(({ field }) => /_(LOGIN|OIDC)_ENABLED$/.test(field.key))?.field;
    if (!toggle) return [];
    const rest = own.filter(({ field }) => field !== toggle);
    return [
      {
        id,
        toggle,
        fields: rest.filter(({ place }) => !place.rare).map(({ field }) => field),
        rare: rest.filter(({ place }) => place.rare).map(({ field }) => field),
      },
    ];
  });
}

/** What letters need to be sent: without it nobody gets a code. */
export const SMTP_KEYS = [
  "SMTP_HOST",
  "SMTP_PORT",
  "SMTP_USERNAME",
  "SMTP_PASSWORD",
  "SMTP_FROM_EMAIL",
] as const;

type Tools = Pick<SettingsFieldTools, "effective" | "configured">;

/** The server offers a method that is on and has all it needs (`webapp_auth_providers`). */
export function offeredLogins({ configured }: Pick<Tools, "configured">): LoginMethodId[] {
  const oidc = (name: string) =>
    ["ENABLED", "CLIENT_ID", "CLIENT_SECRET"].every((part) => configured(`${name}_OIDC_${part}`));
  const offered: Record<LoginMethodId, boolean> = {
    telegram: configured("TELEGRAM_LOGIN_ENABLED"),
    email:
      configured("EMAIL_LOGIN_ENABLED") &&
      (configured("QA_AUTH_ENABLED") || SMTP_KEYS.every(configured)),
    google: oidc("GOOGLE"),
    yandex: oidc("YANDEX"),
    discord: oidc("DISCORD"),
    passkey: configured("PASSKEY_LOGIN_ENABLED"),
    qr: configured("QR_LOGIN_ENABLED"),
  };
  return LOGIN_METHOD_IDS.filter((id) => offered[id]);
}

/** Why a method is not on the sign-in screen, if it is not: the words of its status. */
export function missingLogin(
  { id, toggle }: Pick<LoginMethod, "id" | "toggle">,
  { value, configured }: Pick<SettingsFieldTools, "value" | "configured">
): "disabled" | "settings_login_server_off" | "settings_login_not_ready" | undefined {
  if (!value(toggle)) return "disabled";
  if (toggle.inactive) return "settings_login_server_off";
  return offeredLogins({ configured }).includes(id) ? undefined : "settings_login_not_ready";
}

export const loginWideKey = (id: LoginMethodId) => `${id.toUpperCase()}_LOGIN_WIDE_BUTTON`;
/** These settings stand in one fold: whatever leads to one of them opens it. */
export const LOGIN_WIDE_FOLD = "login-wide";
export const isLoginWide = (key: string) => key.endsWith("_LOGIN_WIDE_BUTTON");

/** The sign-in screen as it will be with the settings of the page, the unsaved ones too. */
export function loginPreview({ effective, configured }: Tools): BuilderPreviewLogin {
  const on = (key: string) => Boolean(effective(key));
  const authProviders = offeredLogins({ configured });
  return {
    title: String(effective("WEBAPP_TITLE") || ""),
    authProviders,
    emailAuthEnabled: authProviders.includes("email"),
    compactLoginEnabled: on("WEBAPP_COMPACT_LOGIN_ENABLED"),
    wideAuthProviders: LOGIN_METHOD_IDS.filter((id) => on(loginWideKey(id))),
    registrationInviteOnlyEnabled: on("REGISTRATION_INVITE_ONLY_ENABLED"),
    maintenanceModeEnabled: on("MAINTENANCE_MODE_ENABLED"),
    maintenanceAutoEnabled: on("MAINTENANCE_MODE_AUTO_ENABLED"),
    primaryColor: String(effective("WEBAPP_PRIMARY_COLOR") || ""),
    telegramOAuthClientId: Number(effective("TELEGRAM_OAUTH_CLIENT_ID")) || 0,
  };
}

const REWARD = /^LINK_REWARD_([A-Z]+)_(ENABLED|DAYS|BALANCE_MINOR|.+_GB)$/;

export type LoginReward = {
  id: LoginMethodId;
  toggle: AdminSettingField;
  /** Days, money, traffic and premium traffic, in the order of the manifest. */
  amounts: AdminSettingField[];
};

/** The reward for the first link of each way to sign in: one row of a table. */
export function loginRewards(fields: readonly AdminSettingField[]): LoginReward[] {
  return LOGIN_METHOD_IDS.flatMap((id) => {
    const own = fields.filter((field) => REWARD.exec(field.key)?.[1] === id.toUpperCase());
    const toggle = own.find((field) => field.key.endsWith("_ENABLED"));
    return toggle ? [{ id, toggle, amounts: own.filter((field) => field !== toggle) }] : [];
  });
}
