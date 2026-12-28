/**
 * The colour of words written over an accent: what reads on it. A theme names the text over
 * its accent (`accent_contrast`) for one accent, and the button under it may be of another
 * colour: the shop's main colour takes the place of the base's accent, the light scheme
 * darkens the main button, Windows 95 draws it in its caption's blue. The server does the
 * same (`backend/config/webapp_theme_ink.py`).
 */

/**
 * How light a #rrggbb colour is, 0 to 1 (WCAG relative luminance), or null for anything else;
 * `share` — of the colour mixed with black.
 */
export function luminance(hex: string, share = 1): number | null {
  const match = /^#([0-9a-f]{6})$/i.exec(String(hex || "").trim());
  if (!match) return null;
  const channel = (offset: number) => {
    const value = (parseInt(match[1].slice(offset, offset + 2), 16) * share) / 255;
    return value <= 0.03928 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * channel(0) + 0.7152 * channel(2) + 0.0722 * channel(4);
}

/** The ink with the higher contrast ratio against an accent: dark or white; "" for no hex. */
export function accentInk(hex: string): string {
  const value = luminance(hex);
  if (value === null) return "";
  return (value + 0.05) / 0.05 >= 1.05 / (value + 0.05) ? "#03100a" : "#ffffff";
}

const READABLE = 4.5;

function ratio(one: number, other: number): number {
  return (Math.max(one, other) + 0.05) / (Math.min(one, other) + 0.05);
}

/**
 * The text over the accent when the accent is the shop's main colour: the theme's
 * `accent_contrast` was made for the accent of its base, white for its dark green, and is
 * no ink for a bright one of the shop. "" while the theme's own reads (or is no hex).
 */
export function shopAccentInk(accent: unknown, contrast: unknown): string {
  const [on, own] = [luminance(String(accent)), luminance(String(contrast))];
  if (on === null || own === null) return "";
  return ratio(on, own) >= READABLE ? "" : accentInk(String(accent));
}

/** The main button of Windows 95 (the lighter of its two schemes' captions). */
const WINDOWS_95_BUTTON = "#183e80";

/**
 * Whether the text over the accent reads on the main button of a theme with this base: the
 * core's button of the light scheme (half the accent, half black) or Windows 95's. A button
 * whose colour is not known here takes what the owner chose.
 */
export function readsOnMainButton(ink: unknown, accent: unknown, base: string): boolean {
  const own = luminance(String(ink));
  const ground =
    base === "windows95" ? luminance(WINDOWS_95_BUTTON) : luminance(String(accent), 0.5);
  if (own === null || ground === null) return true;
  // Where white does not read either, the better of the two.
  return ratio(ground, own) >= Math.min(READABLE, ratio(ground, 1));
}
