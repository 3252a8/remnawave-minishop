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
