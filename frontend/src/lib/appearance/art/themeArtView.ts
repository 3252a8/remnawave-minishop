/**
 * The file the Mini App shows for a picture of a theme (`themeArt.ts`): a built-in
 * one in the tone of the scheme, its light file in the light scheme and its dark one
 * in the dark; one of the media library as it is.
 */
import { isMediaUrl } from "$lib/theme/background";
import { glassAccent, glassStill, glassView } from "./glass";
import { builtinGlassName, builtinPictureName, pictureView, type CheckoutTone } from "./pictures";
import screens from "./pictureScreens.generated.json";
import { isThemeBuiltin } from "./themeArt";

/** `points`: how many points of the screen a figure is drawn over, if that is known. */
export function themePictureUrl(value: string, tone: CheckoutTone, points = 0): string {
  if (isThemeBuiltin(value)) {
    const flat = pictureView(value, tone);
    if (flat) return flat.url;
    const figure = builtinGlassName(value);
    if (figure) return glassStill(glassView(figure, { tone }), points);
  }
  return isMediaUrl(value) ? value : "";
}

/**
 * The file of a picture that covers the whole screen. A flat built-in picture is drawn
 * for it anew (`scripts/checkout-art/screens.mjs`): the one of the purchase windows is
 * transparent and ends where their text starts. Anything else is the picture itself.
 */
export function themeScreenUrl(value: string, tone: CheckoutTone, points = 0): string {
  const name = builtinPictureName(value);
  return name
    ? `/checkout-art/screen/${name}-${tone}.webp?v=${screens[name][tone]}`
    : themePictureUrl(value, tone, points);
}

/** A figure as an icon of the menu: its small file, one for both schemes. */
export function themeIconUrl(value: string): string {
  const name = builtinGlassName(value);
  return name ? glassView(name, { tone: "dark" }).small : "";
}

/** `side`: the share of its file the object takes. */
export type ThemeFigure = { url: string; accent: string; side: number };

/** A glass figure of the background: its still picture and the colour of its own light. */
export function themeFigureView(
  value: string,
  tone: CheckoutTone,
  lang: string,
  points = 0
): ThemeFigure | null {
  const name = builtinGlassName(value);
  if (!name) return null;
  const view = glassView(name, { tone, lang });
  return {
    url: glassStill(view, points),
    accent: glassAccent(name, "dark"),
    side: view.square[2],
  };
}
