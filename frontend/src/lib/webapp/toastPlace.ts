import { THEME_SHELL_SETTINGS, type ToastPlace } from "$lib/theme/looks";

const { values, default: CORE_PLACE } = THEME_SHELL_SETTINGS.toast_place;

/**
 * Where the short notices of the cabinet appear, as the shell's attributes say (`toast_place`
 * of looks.ts, named as the Toaster names its positions); the core's own without one.
 */
export function toastPositionOf(attributes: Record<string, string>): ToastPlace {
  const place = attributes["data-toast-place"] ?? "";
  return Object.hasOwn(values, place) ? (place as ToastPlace) : CORE_PLACE;
}

/** Clear of the menu where a theme sets one (styles/theme-nav.css), else the core's 16 px. */
export const TOAST_OFFSET = {
  top: "var(--toast-edge-top, 16px)",
  right: "16px",
  bottom: "var(--toast-edge-bottom, 16px)",
  left: "var(--toast-edge-left, 16px)",
};
