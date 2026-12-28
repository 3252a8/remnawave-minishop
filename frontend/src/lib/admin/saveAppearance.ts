// Settings of the Mini App it reads when it starts: saving one reloads it.
const RELOAD_KEYS = new Set([
  "WEBAPP_LOGO_URL",
  "WEBAPP_USER_THEME_MODE_ENABLED",
  "WEBAPP_ADMIN_THEME_EFFECTS_ENABLED",
  "WEBAPP_COMPACT_LOGIN_ENABLED",
  "WEBAPP_CHECKOUT_ADDON_VALUE_ANIMATION_ENABLED",
  "WEBAPP_CHECKOUT_ADDON_EDITOR_EXPANDED_BY_DEFAULT",
  "WEBAPP_FAVICON_URL",
  "WEBAPP_FAVICON_USE_CUSTOM",
  "WEBAPP_LOGO_FAVICON_URL",
]);

/** Whether saving any of these settings changes what the Mini App was started with. */
export function reloadsFrontend(keys: readonly string[]): boolean {
  return keys.some((key) => RELOAD_KEYS.has(key));
}
