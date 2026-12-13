const FAILURE_PREFIX = "minishop-theme-effects-failed:";
const FAILURE_QUERY = "theme_effects_failed";

export function canRunThemeEffects(key: string, digest: string, reducedMotion: boolean): boolean {
  const query = new URLSearchParams(location.search);
  if (
    reducedMotion ||
    query.get("theme_effects") === "off" ||
    query.get(FAILURE_QUERY) === `${key}.${digest}`
  ) {
    return false;
  }
  try {
    return sessionStorage.getItem(FAILURE_PREFIX + key) !== digest;
  } catch {
    return true;
  }
}

export function markThemeEffectsFailed(key: string, digest: string): void {
  try {
    sessionStorage.setItem(FAILURE_PREFIX + key, digest);
  } catch {
    const url = new URL(location.href);
    url.searchParams.set(FAILURE_QUERY, `${key}.${digest}`);
    history.replaceState(history.state, "", url);
  }
}
