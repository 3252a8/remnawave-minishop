/**
 * What the shop's theme says about the purchase windows (its looks and shell settings):
 * set by the app when its theme is known, read by `resolveCheckoutScenario`. Without a
 * theme (tests, the admin before it loads) the windows look as their templates say.
 */
import type { CheckoutThemeStyle } from "./specialStyle.js";

let current = $state.raw<CheckoutThemeStyle | null>(null);

export function setCheckoutWindowTheme(theme: CheckoutThemeStyle | null): void {
  current = theme;
}

export function checkoutWindowTheme(): CheckoutThemeStyle | null {
  return current;
}
