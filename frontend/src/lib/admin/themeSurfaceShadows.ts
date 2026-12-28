/**
 * The shadows of what floats over the screens: the core's three tokens as a choice of ready
 * ones. The cards' own shadow has its sliders (`style.shape.shadow`).
 */
export const FLOATING_SHADOWS = {
  none: "none",
  light: "0 4px 14px rgba(0, 0, 0, 0.18)",
  deep: "0 28px 72px rgba(0, 0, 0, 0.6)",
  hard: "4px 4px 0 rgba(0, 0, 0, 0.85)",
} as const;
export const FLOATING_SHADOW_TOKENS = ["shadow_strong", "shadow_popover", "shadow_soft"] as const;

/** The choice a value stands for: "base" without one, "own" for a value written by hand. */
export function floatingShadow(value: unknown): string {
  if (value === undefined || value === null || value === "") return "base";
  const known = Object.entries(FLOATING_SHADOWS).find(([, shadow]) => shadow === value);
  return known ? known[0] : "own";
}
export function floatingShadowValue(choice: string): string | undefined {
  return (FLOATING_SHADOWS as Record<string, string>)[choice];
}
