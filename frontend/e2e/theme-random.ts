import { HOME_REGISTRY } from "../src/lib/theme/homeComposition";
import { SCREEN_REGISTRIES } from "../src/lib/theme/screensComposition";
import {
  BLOCK_WIDTHS,
  BUTTONS_LAYOUTS,
  type CompositionRegistry,
} from "../src/lib/theme/composition";
import { THEME_SHELL_SETTINGS } from "../src/lib/theme/looks";
import type { Draft } from "./theme-cabinet-preview";

// A theme of the editor with random settings, the same for the same seed: what an owner may
// choose, each value within its bounds. The settings met one by one are checked elsewhere;
// here they meet each other.

function random(seed: number): () => number {
  let state = Math.imul(seed, 2654435761) >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let mixed = Math.imul(state ^ (state >>> 15), state | 1);
    mixed ^= mixed + Math.imul(mixed ^ (mixed >>> 7), mixed | 61);
    return ((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296;
  };
}

type Registry = CompositionRegistry<string>;

export function randomTheme(seed: number): Draft {
  const next = random(seed);
  const chance = (share: number) => next() < share;
  const pick = <T>(list: readonly T[]): T => list[Math.floor(next() * list.length)];
  const valuesOf = (setting: keyof typeof THEME_SHELL_SETTINGS) =>
    Object.keys(THEME_SHELL_SETTINGS[setting].values).filter((value) => value !== "file");
  /** A number of the range, its ends more often than the rest. */
  const number = (from: number, to: number) => {
    const at = next();
    if (at < 0.5) return at < 0.25 ? from : to;
    return from + Math.round(next() * (to - from));
  };
  /** Some of the settings of a group; the others stay the base's. */
  const some = (group: Record<string, () => unknown>, share = 0.4) =>
    Object.fromEntries(
      Object.entries(group)
        .filter(() => chance(share))
        .map(([name, value]) => [name, value()])
    );
  const shuffled = <T>(list: readonly T[]): T[] =>
    list
      .map((item) => [next(), item] as const)
      .sort((a, b) => a[0] - b[0])
      .map(([, item]) => item);

  const blocks = (registry: Registry) =>
    shuffled(registry.blocks).map((type) => ({
      type,
      ...(registry.variants[type] && chance(0.6) ? { variant: pick(registry.variants[type]) } : {}),
      ...(chance(0.4) ? { width: pick(BLOCK_WIDTHS) } : {}),
      ...(!registry.wideOnPhone.includes(type) && chance(0.35) ? { phone_width: 3 } : {}),
      ...(!registry.pinned.includes(type) && chance(0.1) ? { hidden: true } : {}),
    }));
  const spacing = () => some({ gap: () => 2 * number(0, 20), pad: () => 2 * number(0, 16) });
  const screen = (registry: Registry) =>
    some({ blocks: () => blocks(registry), spacing }, 0.7) as object;

  return {
    based_on: pick(["dark", "dark", "windows95", "ascii"] as const),
    style: {
      ...some({
        spacing,
        material: () => ({ kind: pick(valuesOf("material")) }),
        progress: () => ({ kind: pick(valuesOf("progress")), height: number(4, 20) }),
        icons: () => ({ size: number(14, 28) }),
        background: () => ({ kind: pick(["plain", "dots", "grid", "light", "shapes"]) }),
      }),
      type: some({
        ui: () => pick(valuesOf("font_ui")),
        display: () => pick(valuesOf("font_display")),
        buttons: () => pick(valuesOf("font_button")),
        caps: () => true,
      }),
      shape: some({
        radius: () => number(0, 32),
        border: () => ({ width: number(0, 4), color: pick(valuesOf("border_color")) }),
        shadow: () => ({ x: number(-8, 8), y: number(0, 16), blur: number(0, 40) }),
      }),
      buttons: some({
        fill: () => pick(valuesOf("button_fill")),
        height: () => 2 * number(17, 32),
        caps: () => true,
      }),
    },
    screens: {
      cabinet: {
        nav: {
          phone: some({
            format: () => pick(valuesOf("nav")),
            place: () => pick(valuesOf("nav_place")),
            active: () => pick(valuesOf("nav_active")),
            labels: () => pick(valuesOf("nav_labels")),
          }),
          desktop: some({ format: () => pick(valuesOf("nav_desktop")) }),
        },
        home: {
          ...screen(HOME_REGISTRY as unknown as Registry),
          buttons: some({ layout: () => pick(BUTTONS_LAYOUTS) }),
        },
        ...Object.fromEntries(
          Object.entries(SCREEN_REGISTRIES).map(([name, registry]) => [
            name,
            screen(registry as unknown as Registry),
          ])
        ),
      },
    },
  };
}
