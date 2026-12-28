import { describe, expect, it } from "vitest";
import {
  activityAgo,
  deviceFreshness,
  idleDevice,
  latestFirst,
  SEATS_LIMIT,
  seatsOf,
  shelfAlone,
  shelfGridStyle,
  shelfPlaces,
} from "./devicesViews";

const NOW = Date.parse("2026-12-19T12:00:00Z");
const ago = (hours: number) => new Date(NOW - hours * 3600_000).toISOString();

describe("the views of the list of devices", () => {
  it("shows the free places in one tile, or as the theme says, and none without a limit", () => {
    expect(shelfPlaces(5, 3)).toEqual({ kind: "one", count: 2 });
    expect(shelfPlaces(5, 3, "each")).toEqual({ kind: "each", count: 2 });
    expect(shelfPlaces(30, 2, "each")).toEqual({ kind: "one", count: 28 });
    expect(shelfPlaces(5, 3, "none")).toEqual({ kind: "none" });
    expect(shelfPlaces(0, 2)).toEqual({ kind: "none" });
    expect(shelfPlaces(null, 2)).toEqual({ kind: "none" });
    // Without a limit the tile stays where it connects a device.
    expect(shelfPlaces(null, 2, "one", true)).toEqual({ kind: "one", count: null });
    expect(shelfPlaces(null, 2, "none", true)).toEqual({ kind: "none" });
    expect(shelfPlaces(3, 3)).toEqual({ kind: "none" });
    expect(shelfPlaces(3, 5)).toEqual({ kind: "none" });
  });

  it("fills every row of the shelf: the last tile takes what is left", () => {
    const grid = (tiles: number) =>
      Object.fromEntries(
        shelfGridStyle(tiles)
          .split(";")
          .map((part) => part.replace("--shelf-", "").split(":"))
      );
    expect(grid(3)).toMatchObject({ "cols-2": "2", "last-2": "2", "cols-4": "3", "last-4": "1" });
    expect(grid(4)).toMatchObject({ "last-2": "1", "cols-3": "3", "last-3": "3" });
    expect(grid(1)).toMatchObject({ "cols-2": "1", "last-2": "1", "cols-5": "1" });
    for (let tiles = 1; tiles <= 20; tiles += 1)
      for (const most of [2, 3, 4, 5]) {
        const { [`cols-${most}`]: columns, [`last-${most}`]: last } = grid(tiles);
        expect((tiles - 1 + Number(last)) % Number(columns)).toBe(0);
      }
  });

  it("puts the latest first and those without data at the end, and tells the unused one", () => {
    const devices = [
      { id: "old", last_connected_at: ago(24 * 30), can_disconnect: true },
      { id: "none", last_connected_at: null, can_disconnect: true },
      { id: "now", last_connected_at: ago(0.5), can_disconnect: true },
      { id: "older", last_connected_at: ago(24 * 60), can_disconnect: false },
      { id: "week", last_connected_at: ago(48), can_disconnect: true },
      { id: "broken", last_connected_at: "not a date", can_disconnect: true },
    ];
    expect(latestFirst(devices).map((device) => device.id)).toEqual([
      "now",
      "week",
      "old",
      "older",
      "none",
      "broken",
    ]);
    expect(devices.map((device) => deviceFreshness(device, NOW))).toEqual([
      "old",
      "unknown",
      "day",
      "old",
      "week",
      "unknown",
    ]);
    // Only one that can be disconnected, unused for a week at least, and not the only one.
    expect(idleDevice(devices, NOW)?.id).toBe("old");
    expect(idleDevice(devices.slice(1, 3), NOW)).toBeNull();
    expect(idleDevice(devices.slice(0, 1), NOW)).toBeNull();
  });

  it("has a seat for every place, and one for the rest of very many", () => {
    expect(seatsOf(3, 5)).toEqual({ devices: 3, more: 0, free: 2, columns: 5 });
    expect(seatsOf(0, 5)).toEqual({ devices: 0, more: 0, free: 5, columns: 5 });
    expect(seatsOf(5, 5)).toEqual({ devices: 5, more: 0, free: 0, columns: 5 });
    expect(seatsOf(4, 3)).toMatchObject({ devices: 4, free: 0 });
    expect(seatsOf(12, 15)).toMatchObject({ devices: 12, free: 3, columns: 5 });
    // Without a limit there is always a place for one more.
    expect(seatsOf(3, null)).toEqual({ devices: 3, more: 0, free: 1, columns: 4 });
    for (const [devices, limit] of [
      [2, 100],
      [40, 100],
      [40, null],
      [100, 100],
      [23, 24],
    ] as const) {
      const seats = seatsOf(devices, limit);
      expect(seats.devices + seats.more).toBe(devices);
      expect(seats.devices + (seats.more ? 1 : 0) + seats.free).toBeLessThanOrEqual(SEATS_LIMIT);
      expect(seats.free > 0).toBe(limit === null || limit > devices);
    }
  });

  it("knows where the last tile is alone in its row", () => {
    expect(shelfAlone(1)).toBe("2 3 4 5");
    expect(shelfAlone(3)).toBe("2");
    expect(shelfAlone(4)).toBe("3");
    expect(shelfAlone(6)).toBe("5");
    expect(shelfAlone(8)).toBe("");
  });

  it("says how long ago in minutes, hours or days", () => {
    expect(activityAgo(NOW - 5 * 60_000, NOW)).toEqual({ value: 5, unit: "minute" });
    expect(activityAgo(NOW - 3 * 3600_000, NOW)).toEqual({ value: 3, unit: "hour" });
    expect(activityAgo(NOW - 50 * 3600_000, NOW)).toEqual({ value: 2, unit: "day" });
  });
});
