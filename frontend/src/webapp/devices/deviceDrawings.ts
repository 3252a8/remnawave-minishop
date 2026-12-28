/**
 * The drawings of the devices (DeviceDrawing.svelte), all on one floor: the box of the
 * picture, the body, the screen with the light of its wallpaper, the lamps of a router.
 * The colours are the theme's (styles/theme-devices.css).
 */
import type { DeviceShape } from "$lib/webapp/deviceGlyph.js";

/** x, y, width, height, the radius of the corners. */
type Box = readonly [number, number, number, number, number];
/** The centre and the radius. */
type Round = readonly [number, number, number];

export type DeviceDrawingShape = {
  box: string;
  body: readonly Box[];
  /** A path of the body: the base of a laptop, the foot of a monitor. */
  stand?: string;
  legs?: readonly string[];
  screen?: Box;
  light: readonly Round[];
  dark?: readonly Box[];
  lamps?: readonly Box[];
};

export const DEVICE_DRAWINGS: Record<DeviceShape, DeviceDrawingShape> = {
  phone: {
    box: "31 4 38 74",
    body: [[33, 6, 34, 68, 7]],
    screen: [36, 9, 28, 62, 4.5],
    light: [
      [52, 33, 10.5],
      [43.5, 49, 5.5],
    ],
    dark: [[45, 12, 10, 3, 1.5]],
  },
  tablet: {
    box: "22 4 56 74",
    body: [[24, 8, 52, 66, 6]],
    screen: [28, 12, 44, 58, 3],
    light: [
      [54, 36, 14],
      [40, 57, 7.5],
    ],
  },
  laptop: {
    box: "6 4 88 74",
    body: [[17, 14, 66, 49, 4]],
    stand: "M8 64h84l-2.5 7a4 4 0 0 1-3.8 2.7H14.3A4 4 0 0 1 10.5 71z",
    screen: [20.5, 17.5, 59, 41, 1.5],
    light: [
      [56, 36, 14.5],
      [38, 48, 7],
    ],
    dark: [[42, 64, 16, 2.5, 1]],
  },
  desktop: {
    box: "10 4 80 74",
    body: [[12, 8, 76, 51, 4]],
    stand: "M44 59h12v11h11v4H33v-4h11z",
    screen: [15.5, 11.5, 69, 44, 1.5],
    light: [
      [57, 31, 15.5],
      [36, 44, 7.5],
    ],
  },
  tv: {
    box: "2 4 96 74",
    legs: ["M24 64l-5 10", "M76 64l5 10"],
    body: [[4, 10, 92, 55, 3]],
    screen: [6.5, 12.5, 87, 50, 1],
    light: [
      [58, 35, 18],
      [32, 50, 8.5],
    ],
  },
  router: {
    box: "10 4 80 74",
    body: [
      [20, 14, 5, 38, 2.5],
      [47.5, 14, 5, 38, 2.5],
      [75, 14, 5, 38, 2.5],
      [12, 48, 76, 26, 6],
    ],
    light: [],
    lamps: [
      [21, 58, 35, 6, 3],
      [72, 57, 8, 8, 4],
    ],
  },
};
