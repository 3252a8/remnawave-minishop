/**
 * The arrangement of the cabinet's screens besides the home one a theme gives
 * (`layout.devices`, `layout.bonuses`, `layout.settings`, `layout.support` of the theme
 * entry, compiled from `screens.cabinet` of `builder.json`): the order of the blocks,
 * the hidden ones, their widths and variants, a computer's own arrangement, where the
 * blocks stand and the spacing (lib/theme/composition.ts). Read leniently, as
 * `backend/config/webapp_theme_screens.py` reads it. A theme without one keeps the
 * core's screen.
 */
import {
  composedCells,
  readAlign,
  readArrangement,
  readSpacing,
  type Arrangement,
  type ComposedCell,
  type CompositionSpacing,
  type ScreenAlign,
} from "$lib/theme/composition";
import {
  BONUSES_REGISTRY,
  DEVICES_REGISTRY,
  SETTINGS_REGISTRY,
  SUPPORT_REGISTRY,
  type BonusesBlock,
  type DevicesBlock,
  type ScreenRegistry,
  type SettingsGroup,
  type SupportBlock,
} from "$lib/theme/screensComposition";

import { readDevicesParams, type DevicesParams } from "$lib/theme/devicesParams";

export {
  BONUSES_BLOCKS,
  SETTINGS_GROUPS,
  SETTINGS_OPTIONAL_GROUPS,
  type BonusesBlock,
  type SettingsGroup,
} from "$lib/theme/screensComposition";

/** A screen of a theme: its arrangement, a computer's own and the place and spacing. */
export type ScreenComposition<T extends string> = Arrangement<T> & {
  desktop: Arrangement<T> | null;
  align: ScreenAlign | "";
  spacing: CompositionSpacing;
};

/** «Devices» of a theme: the parameters of its blocks beside the arrangement. */
export type DevicesComposition = ScreenComposition<DevicesBlock> & {
  params: DevicesParams;
  desktopParams: DevicesParams;
};

export type ThemeScreenLayout = {
  devices: DevicesComposition | null;
  bonuses: ScreenComposition<BonusesBlock> | null;
  settings: ScreenComposition<SettingsGroup> | null;
  support: ScreenComposition<SupportBlock> | null;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value && typeof value === "object" && !Array.isArray(value));
}

function composition<T extends string>(
  value: unknown,
  registry: ScreenRegistry<T>
): ScreenComposition<T> | null {
  if (!isRecord(value)) return null;
  return {
    ...readArrangement(value, registry),
    desktop: isRecord(value.desktop) ? readArrangement(value.desktop, registry) : null,
    align: readAlign(value.align),
    spacing: readSpacing(value.spacing, registry),
  };
}

/** The arrangement of the screens of a theme entry, read leniently. */
export function themeScreenLayout(entry: unknown): ThemeScreenLayout {
  const layout = isRecord(entry) && isRecord(entry.layout) ? entry.layout : {};
  const devices = composition(layout.devices, DEVICES_REGISTRY);
  const rawDevices = isRecord(layout.devices) ? layout.devices : {};
  return {
    devices: devices
      ? {
          ...devices,
          params: readDevicesParams(rawDevices.params),
          desktopParams: readDevicesParams(
            isRecord(rawDevices.desktop) ? rawDevices.desktop.params : undefined
          ),
        }
      : null,
    bonuses: composition(layout.bonuses, BONUSES_REGISTRY),
    settings: composition(layout.settings, SETTINGS_REGISTRY),
    support: composition(layout.support, SUPPORT_REGISTRY),
  };
}

/**
 * The blocks of a screen to draw, in order, with their width and variant: the theme's
 * order first, the rest in the core's; on a computer its own arrangement when the theme
 * has one. Without a theme's arrangement the core's blocks in the core's order.
 */
export function screenCells<T extends string>(
  layout: ScreenComposition<T> | null,
  registry: ScreenRegistry<T>,
  wide = false
): ComposedCell<T>[] {
  const empty = { order: [], hidden: [], width: {}, variant: {} };
  const own = wide && layout?.desktop?.order.length ? layout.desktop : layout;
  return composedCells(own || empty, registry);
}

/**
 * The blocks of «Support». A theme that names no order (it only sets a view, the place or
 * the spacing) keeps the core's own: an open request stands over the help.
 */
export function supportCells(
  layout: ThemeScreenLayout["support"],
  wide: boolean,
  ticketsFirst: boolean
): ComposedCell<SupportBlock>[] {
  const cells = screenCells(layout, SUPPORT_REGISTRY, wide);
  const help = cells.some((cell) => cell.type === "help");
  if (!ticketsFirst || !help || supportOrdered(layout)) return cells;
  const list = cells.filter((cell) => cell.type === "list");
  return cells
    .filter((cell) => cell.type !== "list")
    .flatMap((cell) => (cell.type === "help" ? [...list, cell] : [cell]));
}

/** Whether the theme says in what order the blocks of «Support» stand. */
export function supportOrdered(layout: ThemeScreenLayout["support"]): boolean {
  return Boolean(layout?.order.length || layout?.desktop?.order.length);
}

/** The parameters of the blocks of «Devices», of the same list `screenCells()` takes. */
export function devicesParams(layout: DevicesComposition | null, wide = false): DevicesParams {
  return (wide && layout?.desktop?.order.length ? layout.desktopParams : layout?.params) || {};
}

/**
 * Whether the button for more places stays in the card of the places («Devices»). `phone` —
 * a screen under 1024 px, where the theme may have given either a half of the row.
 */
export function topupInSummary(
  cells: readonly ComposedCell<DevicesBlock>[],
  phone = false
): boolean {
  const at = cells.findIndex((cell) => cell.type === "summary");
  const pair = cells.slice(at, at + 2);
  const whole = (cell: ComposedCell) => cell.width === 6 && !(phone && cell.phone_width === 3);
  return at >= 0 && pair[1]?.type === "topup" && pair.every(whole);
}

/**
 * Whether the language and the mode stay in the card of the general group of «Settings», as
 * in the core: that group is in the core's view and they come right after it with nothing of
 * their own — a view, a width, an outline or a picture takes them out into a card.
 */
export function lookInGeneral(cells: readonly ComposedCell<SettingsGroup>[]): boolean {
  const at = cells.findIndex((cell) => cell.type === "general");
  const [general, look] = cells.slice(at, at + 2);
  return (
    at >= 0 &&
    general.variant === "list" &&
    look?.type === "look" &&
    look.variant === "list" &&
    look.width === 6 &&
    !look.outline &&
    !look.picture
  );
}

/**
 * Whether a theme shows the conversation as a block of «Support»: the opened request is
 * then drawn in the list's screen, not on one of its own. `wide` — a computer (1024 px).
 */
export function supportChatInline(layout: ThemeScreenLayout["support"], wide: boolean): boolean {
  return screenCells(layout, SUPPORT_REGISTRY, wide).some((cell) => cell.type === "chat");
}

/** The order of a screen's blocks: `screenCells()` without the widths and variants. */
export function screenOrder<T extends string>(
  layout: ScreenComposition<T> | null,
  registry: ScreenRegistry<T>
): T[] {
  return screenCells(layout, registry).map((cell) => cell.type);
}

/**
 * The spacing of a theme's screen as variables of its `<main>` (`theme-composition.css`):
 * between the blocks, at the sides of the screen, above the blocks.
 */
export function screenSpacingStyle(spacing: CompositionSpacing | undefined): string | undefined {
  // Concatenated, not a template: the class index reads a «name-${» as a prefix of classes.
  const parts = Object.entries(spacing || {}).map(
    ([name, value]) => "--screen-" + name + ":" + String(value) + "px"
  );
  return parts.length ? parts.join(";") : undefined;
}

export { DEVICES_REGISTRY, BONUSES_REGISTRY, SETTINGS_REGISTRY, SUPPORT_REGISTRY };
