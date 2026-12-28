/**
 * What the views of «Devices» a theme chooses draw (`layout.devices`): the places of the
 * shelf and when a device was last there.
 *
 * That is `last_connected_at` of the devices API: the panel's last update of the device's
 * record, when it last fetched the subscription — not «online». A device without it stands
 * at the end; nothing is made up.
 */
import type { FreePlaces } from "$lib/theme/devicesParams";

export type ShelfPlaces =
  /** No tile: no free place, no limit and no way to connect, or the theme shows none. */
  | { kind: "none" }
  /** A tile for each free place. */
  | { kind: "each"; count: number }
  /** One tile that says how many are free; null: as many as one likes. */
  | { kind: "one"; count: number | null };

/** Free places beyond this many are one tile whatever the theme says: no grid of dashes. */
export const SHELF_EACH_LIMIT = 4;

/** The free places of the shelf for a limit and a count of devices, as the theme shows them. */
export function shelfPlaces(
  limit: number | null,
  devices: number,
  show: FreePlaces = "one",
  /** The tile connects a device: without a limit there is a place for it too. */
  connects = false
): ShelfPlaces {
  if (show === "none") return { kind: "none" };
  if (limit === null) return connects ? { kind: "one", count: null } : { kind: "none" };
  if (!Number.isFinite(limit) || limit <= 0) return { kind: "none" };
  const free = Math.max(0, Math.trunc(limit) - devices);
  if (free === 0) return { kind: "none" };
  return { kind: show === "each" && free <= SHELF_EACH_LIMIT ? "each" : "one", count: free };
}

/** The most columns of the shelf, by its width (`DevicesShelf.svelte`). */
export const SHELF_COLUMNS = [2, 3, 4, 5] as const;

/**
 * The grid of a shelf of `tiles` as its variables: for every width as many columns as it
 * has room for and tiles to fill, and how many of them the last tile takes, so no row
 * ends with a hole.
 */
export function shelfGridStyle(tiles: number): string {
  // Concatenated, not a template: the class index reads a «name-${» as a prefix of classes.
  return SHELF_COLUMNS.map((most) => {
    const columns = Math.max(1, Math.min(most, tiles));
    const last = columns - ((Math.max(1, tiles) - 1) % columns);
    return "--shelf-cols-" + most + ":" + columns + ";--shelf-last-" + most + ":" + last;
  }).join(";");
}

type Dated = { last_connected_at?: string | null };

/** When a device was last active, in milliseconds, or null without the data. */
export function activityTime(device: Dated): number | null {
  const at = device.last_connected_at;
  if (!at) return null;
  const time = Date.parse(at);
  return Number.isFinite(time) ? time : null;
}

/** How long ago a device was there: within a day, a week, longer ago, or no data. */
export const DEVICE_FRESHNESS = ["day", "week", "old", "unknown"] as const;
export type DeviceFreshness = (typeof DEVICE_FRESHNESS)[number];
const DAY = 24 * 3600_000;

export function deviceFreshness(device: Dated, now: number): DeviceFreshness {
  const time = activityTime(device);
  if (time === null) return "unknown";
  const age = now - time;
  if (age < DAY) return "day";
  return age < 7 * DAY ? "week" : "old";
}

/** The devices, the latest there first; those without the data at the end, as they came. */
export function latestFirst<D extends Dated>(devices: readonly D[]): D[] {
  const at = (device: D) => activityTime(device) ?? -Infinity;
  return [...devices].sort((a, b) => (at(a) === at(b) ? 0 : at(b) - at(a)));
}

/** The device unused for the longest, a week at least: the one to take off a full list. */
export function idleDevice<D extends Dated & { can_disconnect?: boolean }>(
  devices: readonly D[],
  now: number
): D | null {
  if (devices.length < 2) return null;
  const idle = latestFirst(devices).filter(
    (device) => device.can_disconnect && deviceFreshness(device, now) === "old"
  );
  return idle.at(-1) ?? null;
}

/** How long ago, in whole minutes, hours or days, for `Intl.RelativeTimeFormat`. */
export function activityAgo(
  time: number,
  now: number
): { value: number; unit: "minute" | "hour" | "day" } {
  const minutes = Math.max(0, Math.round((now - time) / 60_000));
  if (minutes < 60) return { value: minutes, unit: "minute" };
  const hours = Math.round(minutes / 60);
  if (hours < 24) return { value: hours, unit: "hour" };
  return { value: Math.round(hours / 24), unit: "day" };
}

/** The share of the limit as a bar of places: one for each up to this many, else a plain bar. */
export const SEGMENTS_LIMIT = 12;

/** At which of `SHELF_COLUMNS` the last tile has a row to itself: there it lies on its side. */
export function shelfAlone(tiles: number): string {
  return SHELF_COLUMNS.filter((most) => {
    const columns = Math.max(1, Math.min(most, tiles));
    return (Math.max(1, tiles) - 1) % columns === 0;
  }).join(" ");
}

/** The most seats the view «Seats» draws; what is over them is one seat with a number. */
export const SEATS_LIMIT = 24;

export type Seats = {
  /** How many of the devices have a seat of their own. */
  devices: number;
  /** The devices without one. */
  more: number;
  /** The free seats; the first of them connects a device. */
  free: number;
  /** Seats in a row of a phone. */
  columns: number;
};

/** The seats for so many devices and a limit; without a limit one is always free. */
export function seatsOf(devices: number, limit: number | null): Seats {
  const free = limit === null ? 1 : Math.max(0, limit - devices);
  const all = devices + free;
  const shown = all <= SEATS_LIMIT ? devices : Math.min(devices, SEATS_LIMIT - 2);
  const more = devices - shown;
  const seats = {
    devices: shown,
    more,
    free: all <= SEATS_LIMIT ? free : Math.min(free, SEATS_LIMIT - shown - (more ? 1 : 0)),
  };
  const count = seats.devices + (more ? 1 : 0) + seats.free;
  // Rows without a hole where the number allows them.
  const columns = count <= 6 ? count : ([8, 7, 6, 5].find((most) => count % most === 0) ?? 7);
  return { ...seats, columns: Math.max(1, columns) };
}

/** The figure of «Stage» without a choice of the theme. */
export const STAGE_PHONES = "builtin:phones";
