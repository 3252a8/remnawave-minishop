/**
 * The colour of the customer's tariff on the document (`--tariff-colour`): the light of
 * the background `tariff` (styles/theme-background.css) takes it. The tariff's own
 * colour comes from the active checkout template or «Tariffs», as the windows take it;
 * without one, the accent. The last colour is remembered, so the next start draws the
 * light in it at once instead of turning from the accent.
 */
import { shopTariffLook } from "$lib/checkout/tariffAppearance.svelte";
import { activeCheckoutLayout } from "../../webapp/checkout/checkoutTemplate.svelte";

const STORAGE_KEY = "rw_webapp_tariff_light_v1";
const COLOUR = /^#[0-9a-f]{6}$/i;

function setLight(colour: string): void {
  if (typeof document === "undefined") return;
  const style = document.documentElement.style;
  if (colour) style.setProperty("--tariff-colour", colour);
  else style.removeProperty("--tariff-colour");
}

/** The colour of a tariff, as the windows draw it; "" for the accent. */
export function tariffLightColour(key: string): string {
  if (!key) return "";
  const colour =
    activeCheckoutLayout()?.tariffs?.[key]?.accent || shopTariffLook(key)?.accent || "";
  return COLOUR.test(colour) ? colour : "";
}

function remembered(): string {
  try {
    const colour = window.localStorage?.getItem(STORAGE_KEY) || "";
    return COLOUR.test(colour) ? colour : "";
  } catch {
    return "";
  }
}

function remember(colour: string): void {
  try {
    if (colour) window.localStorage?.setItem(STORAGE_KEY, colour);
    else window.localStorage?.removeItem(STORAGE_KEY);
  } catch {
    /* Private mode: the light starts from the accent next time. */
  }
}

/**
 * Follows the tariff of the customer while the component that calls it lives. The
 * remembered colour is set at once, before the first frame of the app.
 */
export function followTariffLight(tariffKey: () => string, loaded: () => boolean): void {
  if (typeof window === "undefined") return;
  setLight(remembered());
  $effect(() => {
    // Until the data is there the tariff is unknown: the remembered colour stays.
    if (!loaded()) return;
    const colour = tariffLightColour(tariffKey());
    setLight(colour);
    remember(colour);
  });
}
