/**
 * A shadow that hardly shows (the theme editor, «Shadow»): its colour is about the
 * background it falls on, so no slider changes anything to see. Told by the contrast of
 * the two colours in the scheme being edited, whatever the scheme is called.
 */
import { keyValue } from "$lib/builder/edits";
import type { ThemeBuilder } from "$lib/theme/builder";
import { builderThemeEntry } from "$lib/theme/builderCompile";
import { SHADOW_DEFAULTS } from "$lib/theme/style";
import { materializeThemeEntry } from "$lib/webapp/themeStyle";
import { luminance } from "../theme/ink";
import type { ThemeVariant } from "./appearanceOptions";

/** Below it (WCAG contrast) a shadow of any density is lost on its background. */
export const SHADOW_FAINT_CONTRAST = 1.3;

/** "black" — a black shadow, "own" — one of another colour, "" — it shows or is off. */
export function faintShadow(
  builder: ThemeBuilder,
  base: unknown,
  variant: ThemeVariant,
  path: "style.shape.shadow" | "style.buttons.shadow"
): "" | "black" | "own" {
  const shadow = keyValue(builder, path);
  if (!shadow || typeof shadow !== "object" || !Object.keys(shadow).length) return "";
  const tokens = (materializeThemeEntry(builderThemeEntry("draft", builder, base), variant)
    ?.tokens || {}) as Record<string, unknown>;
  const chosen = String(keyValue(builder, `${path}.color`) ?? SHADOW_DEFAULTS.color);
  const colour =
    chosen === "dark"
      ? "#000000"
      : chosen === "text" || chosen === "accent"
        ? String(tokens[chosen] || "")
        : chosen;
  const [over, under] = [luminance(colour), luminance(String(tokens.bg || ""))];
  if (over === null || under === null) return "";
  const contrast = (Math.max(over, under) + 0.05) / (Math.min(over, under) + 0.05);
  if (contrast >= SHADOW_FAINT_CONTRAST) return "";
  return over === 0 ? "black" : "own";
}
