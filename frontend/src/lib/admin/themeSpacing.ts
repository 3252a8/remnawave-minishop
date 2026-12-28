/**
 * The spacing of the theme editor (stage R1): one common spacing of every screen in
 * «Spacing and motion» (`style.spacing`: between the blocks, at the sides, above them and
 * the step inside the blocks) and, on a screen's «Screen» tab, its own when «Own spacing»
 * is on (`screens.cabinet.<screen>.spacing`). The compiled layout gives a screen without
 * its own the common values (`builderCompile.ts` `compiledLayout`).
 */
import { keyValue, setKey } from "$lib/builder/edits";
import { withStop } from "$lib/builder/stops";
import type { BuilderStyleSpacing, ThemeBuilder } from "$lib/theme/builder";
import { SPACING_NAMES, type CompositionSpacing, type SpacingName } from "$lib/theme/composition";
import { HOME_REGISTRY } from "$lib/theme/homeComposition";
import { SCREEN_REGISTRIES, type ComposedScreen } from "$lib/theme/screensComposition";

export type SpacedScreen = "home" | ComposedScreen;
type Bounds = { min: number; max: number; step: number; core: number };

const COMMON = "style.spacing";
/** The step inside the blocks: the core's 4 px, 3 and 5 the old density. */
export const INNER_STEPS = [3, 4, 5] as const;
export const CORE_INNER = 4;

export function boundsOf(screen: SpacedScreen, name: SpacingName): Bounds {
  return screen === "home" ? HOME_REGISTRY.spacing[name] : SCREEN_REGISTRIES[screen].spacing[name];
}
const pathOf = (screen: SpacedScreen) => `screens.cabinet.${screen}.spacing`;

function commonOf(builder: ThemeBuilder): BuilderStyleSpacing {
  return (keyValue(builder, COMMON) as BuilderStyleSpacing | undefined) || {};
}

/** A common spacing in pixels, or none: every screen keeps the core's. */
export function commonSpacingOf(builder: ThemeBuilder, name: SpacingName): number | undefined {
  return commonOf(builder)[name];
}

/**
 * The bounds of the common spacing: the screens' own (the home keeps a gap of 10 px of
 * its own, the other screens 12: the core's point of the slider is theirs, and choosing
 * it takes the field out, so the home keeps its 10).
 */
export function commonBoundsOf(name: SpacingName): Bounds {
  return boundsOf("devices", name);
}

/** The common spacing's slider stands on the core's value when it is unset. */
export function commonSpacingShown(builder: ThemeBuilder, name: SpacingName): number {
  return commonSpacingOf(builder, name) ?? commonBoundsOf(name).core;
}

/** A common spacing; the core's own value, or none, takes it out of the theme. */
export function withCommonSpacing(
  builder: ThemeBuilder,
  name: SpacingName,
  value: number | undefined
): ThemeBuilder {
  const own = value === commonBoundsOf(name).core ? undefined : value;
  return setKey(builder, `${COMMON}.${name}`, own);
}

export function innerOf(builder: ThemeBuilder): number {
  return commonOf(builder).inner ?? CORE_INNER;
}

export function withInner(builder: ThemeBuilder, value: number): ThemeBuilder {
  return setKey(builder, `${COMMON}.inner`, value === CORE_INNER ? undefined : value);
}

/** A screen's own spacing, when it has one. */
export function ownSpacingOf(
  builder: ThemeBuilder,
  screen: SpacedScreen
): CompositionSpacing | undefined {
  const own = keyValue(builder, pathOf(screen)) as CompositionSpacing | undefined;
  return own && Object.keys(own).length ? own : undefined;
}

/** What a screen draws: its own value, else the common one, else the core's. */
export function screenSpacingValue(
  builder: ThemeBuilder,
  screen: SpacedScreen,
  name: SpacingName
): number {
  return (
    ownSpacingOf(builder, screen)?.[name] ??
    commonSpacingOf(builder, name) ??
    boundsOf(screen, name).core
  );
}

/**
 * «Own spacing» on: the screen starts from what it had before (`left`), else from what it
 * draws now; off: the common again.
 */
export function withOwnSpacing(
  builder: ThemeBuilder,
  screen: SpacedScreen,
  on: boolean,
  left?: CompositionSpacing
): ThemeBuilder {
  if (!on) return setKey(builder, pathOf(screen), undefined);
  const own =
    left ??
    Object.fromEntries(
      SPACING_NAMES.map((name) => [name, screenSpacingValue(builder, screen, name)])
    );
  return setKey(builder, pathOf(screen), own);
}

/** A screen's own spacing in pixels: written as given, the core's value too. */
export function withScreenSpacingValue(
  builder: ThemeBuilder,
  screen: SpacedScreen,
  name: SpacingName,
  value: number
): ThemeBuilder {
  return setKey(builder, `${pathOf(screen)}.${name}`, value);
}

/**
 * The stops of a spacing's slider in pixels, from the least to the most: the ends and the
 * chosen one named, the core's value named as the core's (`coreLabel`, «12 px · as in the
 * core»), as the shade of windows is.
 */
export function spacingSteps(
  bounds: Bounds,
  chosen: number | undefined,
  coreLabel: (text: string) => string
): { value: string; label: string }[] {
  const stops: number[] = [];
  for (let value = bounds.min; value <= bounds.max; value += bounds.step) stops.push(value);
  return withStop(stops, chosen).map((value) => {
    const text = `${value} px`;
    const named = value === bounds.min || value === bounds.max || value === chosen;
    return {
      value: String(value),
      label: value === bounds.core ? coreLabel(text) : named ? text : "",
    };
  });
}

/** The stops of the step inside the blocks: 3, 4 (the core's, named so) and 5 px. */
export function innerSteps(
  coreLabel: (text: string) => string
): { value: string; label: string }[] {
  return INNER_STEPS.map((step) => ({
    value: String(step),
    label: step === CORE_INNER ? coreLabel(`${step} px`) : `${step} px`,
  }));
}
