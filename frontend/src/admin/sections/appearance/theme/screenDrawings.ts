/**
 * The drawings of the choice cards of «Devices», «Bonuses», «Settings» and «Support»
 * (BuilderDrawing, a canvas of 120 × 78): the variants of their blocks by
 * `<screen>.<block>.<variant>` and their starting layouts by `<screen>.<preset>`.
 */
import type { Shape } from "../../../builder/drawing";

const card = (y: number, height: number): Shape => ["box", 10, y, 100, height, 7];
const row = (y: number): Shape[] => [
  ["key", 16, y + 3, 10, 10, 3],
  ["text", 32, y + 5, 46, 6],
];
const tile = (x: number, y: number, w = 48, h = 28): Shape[] => [
  ["box", x, y, w, h, 6],
  ["key", x + 6, y + 6, 9, 9, 3],
  ["line", x + 6, y + h - 9, w - 18, 4],
];

const DEVICES: Record<string, Shape[]> = {
  "summary.bar": [
    card(18, 42),
    ["text", 18, 26, 50, 7],
    ["hole", 18, 44, 84, 6, 3],
    ["on", 18, 44, 52, 6, 3],
  ],
  "summary.seats": [
    card(8, 62),
    ["key", 16, 16, 20, 26, 4],
    ["key", 40, 16, 20, 26, 4],
    ["ghost", 64, 16, 20, 26, 4],
    ["ghost", 88, 16, 16, 26, 4],
    ["text", 16, 50, 26, 8],
    ["on", 64, 48, 40, 12, 4],
  ],
  "summary.number": [
    card(16, 46),
    ["key", 18, 23, 20, 32, 5],
    ["text", 46, 28, 46, 7],
    ["line", 46, 42, 32, 5],
  ],
  "summary.stage": [
    card(22, 46),
    ["text", 18, 32, 28, 11],
    ["on", 18, 50, 34, 10, 4],
    ["key", 66, 10, 17, 58, 4],
    ["on", 86, 18, 17, 50, 4],
  ],
  "summary.line": [card(27, 24), ["text", 18, 35, 30, 8], ["on", 74, 33, 28, 12, 4]],
  "list.cards": [
    card(6, 30),
    ...row(10),
    ["hole", 16, 26, 88, 6, 3],
    card(42, 30),
    ...row(46),
    ["hole", 16, 62, 88, 6, 3],
  ],
  "list.list": [
    card(8, 54),
    ...row(12),
    ...row(30),
    ...row(48),
    ["right", 98, 14],
    ["right", 98, 32],
    ["right", 98, 50],
  ],
  "list.shelf": [
    ...tile(10, 8),
    ...tile(62, 8),
    ...tile(10, 42),
    ["ghost", 62, 42, 48, 28, 6],
    ["gap", 86, 56],
  ],
  "list.focus": [
    card(6, 66),
    ["key", 18, 12, 18, 30, 4],
    ["text", 46, 16, 50, 7],
    ["line", 46, 28, 36, 4],
    ["on", 16, 56, 18, 12, 4],
    ["hole", 40, 56, 18, 12, 4],
    ["hole", 64, 56, 18, 12, 4],
    ["ghost", 88, 56, 16, 12, 4],
  ],
};

/** The forms of the status of the places (layout.devices.params.summary.status). */
export const STATUS_FORM_DRAWINGS: Record<string, Shape[]> = {
  text: [card(14, 50), ["hole", 18, 26, 84, 6, 3], ["key", 18, 44, 62, 5, 2]],
  badge: [card(14, 50), ["hole", 18, 26, 84, 6, 3], ["key", 18, 40, 44, 14, 7]],
  strip: [card(14, 50), ["hole", 18, 22, 84, 6, 3], ["key", 18, 36, 84, 20, 5]],
  dot: [
    card(14, 50),
    ["hole", 18, 26, 84, 6, 3],
    ["key", 18, 42, 8, 8, 4],
    ["text", 32, 43, 36, 6],
  ],
  none: [card(20, 38), ["hole", 18, 36, 84, 6, 3]],
};

const BONUSES: Record<string, Shape[]> = {
  "referrals.card": [
    card(10, 58),
    ["text", 18, 18, 50, 7],
    ["hole", 18, 32, 84, 10, 4],
    ["on", 18, 50, 84, 10, 4],
  ],
  "referrals.offer": [
    card(14, 56),
    ["key", 18, 24, 40, 15, 3],
    ["line", 62, 32, 16, 5],
    ["box", 84, 6, 22, 24, 8],
    ["on", 18, 46, 54, 10, 4],
    ["hole", 76, 46, 12, 10, 4],
    ["hole", 92, 46, 12, 10, 4],
    ["line", 18, 61, 44, 4],
  ],
  "referrals.road": [
    card(6, 66),
    ["on", 23, 16, 4, 46, 1],
    ["key", 19, 12, 12, 12, 6],
    ["on", 38, 13, 50, 10, 4],
    ["key", 19, 33, 12, 12, 6],
    ["text", 38, 36, 40, 6],
    ["ghost", 19, 54, 12, 12, 6],
    ["text", 38, 57, 48, 6],
  ],
  "referrals.invite": [
    ["box", 18, 4, 84, 40, 4],
    ["text", 26, 14, 34, 7],
    ["line", 26, 26, 26, 4],
    ["key", 70, 10, 24, 24, 3],
    card(38, 34),
    ["on", 18, 54, 66, 10, 4],
    ["hole", 88, 54, 14, 10, 4],
  ],
  "gifts.card": [
    card(10, 58),
    ["key", 18, 18, 14, 14, 4],
    ["text", 38, 20, 50, 7],
    ["hole", 18, 40, 84, 22, 5],
  ],
  "gifts.box": [
    card(14, 56),
    ["text", 18, 24, 34, 8],
    ["line", 18, 37, 26, 5],
    ["key", 74, 6, 28, 7, 2],
    ["box", 77, 13, 22, 24, 3],
    ["key", 86, 13, 4, 24, 1],
    ["on", 18, 50, 54, 11, 4],
    ["hole", 76, 50, 12, 11, 4],
    ["hole", 92, 50, 12, 11, 4],
  ],
  "gifts.line": [
    card(26, 26),
    ["key", 17, 33, 12, 12, 3],
    ["text", 34, 36, 32, 6],
    ["on", 74, 32, 28, 14, 5],
  ],
  "codes.card": [
    card(14, 50),
    ["text", 18, 22, 50, 7],
    ["hole", 18, 38, 58, 14, 5],
    ["on", 80, 38, 22, 14, 5],
  ],
  "codes.line": [card(24, 30), ["hole", 18, 32, 58, 14, 5], ["on", 80, 32, 22, 14, 5]],
  "codes.ticket": [
    ["box", 10, 18, 66, 42, 6],
    ["on", 79, 18, 31, 42, 6],
    ["line", 18, 28, 26, 4],
    ["text", 18, 38, 46, 9],
  ],
};

const SETTINGS_LIST: Shape[] = [card(8, 62), ...row(12), ...row(30), ...row(48)];
/** Two or three choices of a row, the chosen one filled. */
const choice = (y: number, x: number, count: number, w: number): Shape[] =>
  Array.from({ length: count }, (_, at): Shape => [
    at ? "hole" : "on",
    x + at * (w + 2),
    y,
    w,
    10,
    3,
  ]);

const SETTINGS: Record<string, Shape[]> = {
  "profile.card": [
    card(20, 38),
    ["key", 18, 28, 22, 22, 11],
    ["text", 46, 32, 40, 7],
    ["line", 46, 44, 30, 5],
  ],
  "profile.line": [
    card(26, 26),
    ["key", 17, 32, 14, 14, 7],
    ["text", 37, 36, 28, 6],
    ["on", 76, 32, 26, 14, 4],
  ],
  "profile.pass": [
    ["box", 32, 4, 56, 70, 7],
    ["hole", 52, 8, 16, 4, 2],
    ["key", 50, 17, 20, 20, 10],
    ["text", 44, 42, 32, 7],
    ["on", 32, 58, 56, 16, 4],
  ],
  "account.list": SETTINGS_LIST,
  "account.panel": [
    card(6, 30),
    ["text", 18, 14, 28, 9],
    ["key", 62, 14, 12, 12, 6],
    ["key", 77, 14, 12, 12, 6],
    ["ghost", 92, 14, 12, 12, 6],
    ["box", 10, 40, 48, 32, 6],
    ["key", 40, 48, 6, 6, 3],
    ["key", 48, 48, 6, 6, 3],
    ["key", 40, 58, 6, 6, 3],
    ["line", 16, 49, 18, 4],
    ["line", 16, 59, 18, 4],
    ["box", 62, 40, 48, 32, 6],
    ["text", 68, 50, 28, 9],
  ],
  "account.values": [
    card(8, 62),
    ...row(12),
    ...row(30),
    ...row(48),
    ["on", 86, 17, 18, 6, 3],
    ["on", 80, 35, 24, 6, 3],
    ["on", 90, 53, 14, 6, 3],
  ],
  "account.channels": [
    ...[10, 62].flatMap((x): Shape[] => [
      ["box", x, 6, 48, 66, 6],
      ["key", x + 7, 13, 14, 14, 7],
      ["text", x + 7, 32, 28, 6],
      ["line", x + 7, 47, 16, 4],
      ["on", x + 30, 45, 12, 8, 4],
      ["line", x + 7, 60, 16, 4],
    ]),
    ["on", 40, 58, 12, 8, 4],
    ["hole", 92, 58, 12, 8, 4],
  ],
  "general.list": SETTINGS_LIST,
  "general.foot": [
    card(14, 50),
    ["key", 22, 21, 10, 10, 3],
    ["key", 55, 21, 10, 10, 3],
    ["key", 88, 21, 10, 10, 3],
    ["line", 10, 42, 100, 1],
    ["line", 18, 50, 38, 4],
    ["text", 82, 49, 20, 6],
  ],
  "look.list": [card(20, 38), ...row(24), ...row(40), ["updown", 98, 28], ["updown", 98, 44]],
  "look.scenes": [
    card(8, 62),
    ["on", 16, 15, 27, 22, 3],
    ["hole", 47, 15, 27, 22, 3],
    ["hole", 78, 15, 27, 22, 3],
    ["key", 20, 28, 19, 5, 2],
    ["key", 51, 28, 19, 5, 2],
    ["key", 82, 28, 19, 5, 2],
    ["on", 16, 50, 44, 12, 4],
    ["hole", 62, 50, 43, 12, 4],
  ],
  "look.switches": [
    card(18, 42),
    ["key", 16, 25, 10, 10, 3],
    ["text", 32, 27, 20, 6],
    ...choice(25, 64, 2, 19),
    ["key", 16, 43, 10, 10, 3],
    ["text", 32, 45, 20, 6],
    ...choice(43, 64, 3, 12),
  ],
  "menu.list": SETTINGS_LIST,
  "menu.chips": [
    ["box", 10, 24, 48, 14, 5],
    ["key", 16, 28, 6, 6, 2],
    ["line", 27, 29, 24, 4],
    ["box", 62, 24, 48, 14, 5],
    ["key", 68, 28, 6, 6, 2],
    ["line", 79, 29, 24, 4],
    ["box", 10, 42, 100, 14, 5],
    ["key", 40, 46, 6, 6, 2],
    ["line", 51, 47, 28, 4],
  ],
  "menu.showcase": [
    ["box", 10, 10, 48, 28, 6],
    ["key", 38, 10, 20, 18, 6],
    ["text", 16, 27, 22, 6],
    ["box", 62, 10, 48, 28, 6],
    ["key", 90, 10, 20, 18, 6],
    ["text", 68, 27, 22, 6],
    ["box", 10, 42, 100, 26, 6],
    ["key", 88, 42, 22, 18, 6],
    ["text", 16, 57, 30, 6],
  ],
  "codes.card": BONUSES["codes.card"],
  "codes.line": BONUSES["codes.line"],
  "codes.ticket": BONUSES["codes.ticket"],
};

/** The help: its search and the tiles of the topics two in a row. */
const help = (y: number, rows = 1): Shape[] => [
  card(y, 17 + rows * 15),
  ["hole", 16, y + 5, 88, 8, 4],
  ...Array.from({ length: rows }, (_, row): Shape[] => [
    ["on", 16, y + 17 + row * 15, 42, 12, 4],
    ["key", 20, y + 21 + row * 15, 4, 4, 2],
    ["line", 28, y + 21 + row * 15, 24, 4],
    ["on", 62, y + 17 + row * 15, 42, 12, 4],
    ["key", 66, y + 21 + row * 15, 4, 4, 2],
    ["line", 74, y + 21 + row * 15, 24, 4],
  ]).flat(),
];

const SUPPORT: Record<string, Shape[]> = {
  "list.list": [card(8, 62), ["hole", 16, 14, 88, 10, 5], ...row(30), ...row(48)],
  "list.statuses": [
    ["box", 8, 10, 32, 58, 5],
    ["box", 44, 10, 32, 58, 5],
    ["box", 80, 10, 32, 58, 5],
    ["on", 12, 22, 24, 12, 3],
    ["key", 48, 22, 24, 12, 3],
    ["ghost", 48, 38, 24, 12, 3],
    ["ghost", 84, 22, 24, 12, 3],
  ],
};

export const SCREEN_VARIANT_DRAWINGS: Record<string, Shape[]> = {
  ...prefixed("devices", DEVICES),
  ...prefixed("bonuses", BONUSES),
  ...prefixed("settings", SETTINGS),
  ...prefixed("support", SUPPORT),
};

function prefixed(screen: string, drawings: Record<string, Shape[]>): Record<string, Shape[]> {
  return Object.fromEntries(
    Object.entries(drawings).map(([key, shapes]) => [`${screen}.${key}`, shapes])
  );
}

/** The starting layouts, by `<screen>.<preset>`. */
export const PRESET_DRAWINGS: Record<string, Shape[]> = {
  "devices.cards": DEVICES["list.cards"],
  "devices.stage": [
    card(8, 26),
    ["text", 18, 16, 22, 8],
    ["on", 78, 3, 14, 31, 4],
    ...tile(10, 40, 48, 28),
    ...tile(62, 40, 48, 28),
  ],
  "devices.number": [
    card(6, 24),
    ["key", 18, 10, 11, 16, 3],
    ["text", 36, 14, 40, 6],
    card(36, 36),
    ...row(37),
    ...row(53),
  ],
  "devices.focus": [
    card(5, 14),
    ["text", 18, 9, 28, 6],
    card(24, 48),
    ["key", 18, 29, 14, 22, 3],
    ["text", 40, 32, 48, 6],
    ["on", 16, 57, 18, 10, 3],
    ["hole", 40, 57, 18, 10, 3],
    ["ghost", 64, 57, 18, 10, 3],
  ],
  "bonuses.core": [card(6, 18), card(28, 18), card(50, 22)],
  "bonuses.offer": [
    card(8, 38),
    ["key", 18, 16, 36, 12, 3],
    ["on", 18, 33, 60, 8, 3],
    card(49, 9),
    card(61, 9),
  ],
  "bonuses.road": BONUSES["referrals.road"],
  "bonuses.invite": BONUSES["referrals.invite"],
  "settings.list": SETTINGS_LIST,
  "settings.panel": [
    card(3, 11),
    ["key", 15, 5, 7, 7, 4],
    ["box", 10, 17, 58, 20, 5],
    ["key", 16, 23, 9, 9, 5],
    ["key", 28, 23, 9, 9, 5],
    ["ghost", 40, 23, 9, 9, 5],
    ["box", 71, 17, 39, 20, 5],
    ["text", 77, 24, 22, 7],
    ["box", 10, 40, 58, 22, 5],
    ["on", 15, 45, 14, 12, 2],
    ["hole", 32, 45, 14, 12, 2],
    ["hole", 49, 45, 14, 12, 2],
    ["box", 71, 40, 39, 22, 5],
    ["key", 94, 40, 16, 13, 4],
    card(65, 9),
  ],
  "settings.pass": [
    ["box", 10, 6, 38, 66, 6],
    ["hole", 23, 9, 12, 3, 2],
    ["key", 20, 17, 18, 18, 9],
    ["text", 17, 41, 24, 6],
    ["on", 10, 58, 38, 14, 4],
    ["box", 53, 6, 57, 66, 6],
    ...[14, 30, 46, 60].flatMap((y): Shape[] => [
      ["text", 59, y, 20, 5],
      ["on", 90, y, 14, 5, 2],
    ]),
  ],
  "settings.channels": SETTINGS["account.channels"],
  "support.tickets": [card(4, 12), card(20, 20), ...row(22), ...help(44)],
  "support.chat": [
    card(4, 50),
    ["hole", 16, 10, 50, 9, 4],
    ["on", 54, 22, 50, 9, 4],
    ["hole", 16, 34, 40, 9, 4],
    ["box", 10, 58, 100, 14, 5],
  ],
  "support.help": [...help(3, 2), card(54, 11), ["on", 10, 68, 100, 7, 3]],
};
