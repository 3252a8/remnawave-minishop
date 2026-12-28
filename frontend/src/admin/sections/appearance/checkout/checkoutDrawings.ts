import type { CheckoutBlockType, CheckoutBlockView, CheckoutScenario } from "$lib/checkout/layout";
import { DRAWING_HEIGHT, type Shape } from "../../../builder/drawing";

/**
 * Schematic drawings for the choice cards of the template editor, on the canvas of
 * `admin/builder/drawing.ts`.
 */
/** A row of equal shapes; the one at `on` is the chosen one. */
function repeat(
  count: number,
  on: number,
  shape: (index: number, tone: "on" | "box") => Shape
): Shape[] {
  return Array.from({ length: count }, (_, index) => shape(index, index === on ? "on" : "box"));
}

/** Rows one under another, the first chosen: a name on the left, a price or a mark on the right. */
function rows(count: number, content: (y: number, first: boolean) => Shape[]): Shape[] {
  const height = count === 3 ? 18 : 24;
  const gap = count === 3 ? 5 : 8;
  const top = (DRAWING_HEIGHT - count * height - (count - 1) * gap) / 2;
  return Array.from({ length: count }, (_, index) => {
    const y = top + index * (height + gap);
    const row: Shape = [index ? "box" : "on", 14, y, 92, height];
    return [row, ...content(y + height / 2, !index)];
  }).flat();
}

const radio = (x: number, y: number, on: boolean): Shape[] => [
  ["hole", x, y - 4, 8, 8, 4],
  ...(on ? ([["key", x + 2, y - 2, 4, 4, 2]] as Shape[]) : []),
];
const words = (x: number, y: number, width: number): Shape[] => [
  ["text", x, y - 5, width, 4],
  ["line", x, y + 2, width * 1.5, 3],
];

/** The blocks above and below, for a view that is only a line or a row of the window. */
const AROUND: Shape[] = [
  ["ghost", 14, 4, 92, 16],
  ["ghost", 14, 58, 92, 16],
];
/** The top of a window with its back button. */
const WINDOW_TOP: Shape[] = [
  ["hole", 12, 8, 96, 78, 9],
  ["box", 19, 15, 13, 13, 4],
];
/** A window from top to bottom. */
const WINDOW: Shape = ["hole", 26, 4, 68, 70, 8];

const PLAIN_TEXT: Shape[] = [
  ...AROUND,
  ["key", 14, 28, 84, 4],
  ["key", 14, 37, 92, 4],
  ["key", 14, 46, 50, 4],
];
const CARD_TEXT: Shape[] = [
  ["ghost", 14, 2, 92, 12],
  ["ghost", 14, 64, 92, 12],
  ["on", 14, 20, 92, 38],
  ["line", 23, 29, 66, 4],
  ["line", 23, 37, 74, 4],
  ["line", 23, 45, 38, 4],
];

/** Packages of an add-on purchase, where other screens have sliders. */
const PACKAGES: Shape[] = rows(2, (y, first) => [
  ...radio(22, y, first),
  ...words(36, y, 22),
  ["text", 82, y - 3, 17, 6],
]);

/** Cells between two thin lines, the first one chosen. */
function strip(count: number, labels = true): Shape[] {
  const width = 104 / count;
  return [
    ["line", 8, 22, 104, 1.5, 0],
    ["on", 8, 23.5, width, 30, 0],
    ["line", 8, 54, 104, 1, 0],
    ...Array.from({ length: count }, (_, index): Shape[] => {
      const x = 8 + index * width;
      return [
        ...(index ? ([["line", x, 23.5, 1, 30, 0]] as Shape[]) : []),
        ...(labels ? ([["line", x + 5, 30, width * 0.5, 3]] as Shape[]) : []),
        [index ? "text" : "key", x + 5, labels ? 39 : 35, width * 0.62, 6],
      ];
    }).flat(),
  ];
}

type ViewDrawings = {
  [Type in CheckoutBlockType]: Record<Exclude<CheckoutBlockView<Type>, "hidden">, Shape[]>;
};

const VIEWS: ViewDrawings = {
  header: {
    bar: [
      ...WINDOW_TOP,
      ["key", 38, 16, 30, 5],
      ["line", 38, 24, 52, 3],
      ["ghost", 19, 37, 82, 15],
      ["ghost", 19, 57, 82, 15],
    ],
    hero: [
      ...WINDOW_TOP,
      ["key", 19, 36, 58, 10, 3],
      ["line", 19, 51, 66, 3],
      ["ghost", 19, 61, 82, 13],
    ],
    center: [
      ...WINDOW_TOP,
      ["key", 47, 16, 26, 5],
      ["line", 51, 24, 18, 3],
      ["ghost", 19, 37, 82, 15],
      ["ghost", 19, 57, 82, 15],
    ],
    caption: [
      ["hole", 12, 8, 96, 78, 9],
      ["key", 20, 17, 24, 3],
      ["line", 20, 23, 17, 3],
      ["text", 88, 16, 11, 4],
      ["line", 86, 23, 14, 1, 0],
      ["ghost", 19, 37, 82, 15],
      ["ghost", 19, 57, 82, 15],
    ],
  },
  description: { plain: PLAIN_TEXT, card: CARD_TEXT },
  text: { plain: PLAIN_TEXT, card: CARD_TEXT },
  tariffs: {
    carousel: [
      ["ghost", 8, 14, 32, 44],
      ["ghost", 80, 14, 32, 44],
      ["on", 39, 4, 42, 60, 7],
      ["hole", 50, 10, 20, 20, 10],
      ["text", 47, 36, 26, 5],
      ["line", 50, 45, 20, 3],
      ["key", 50, 53, 20, 5],
      ["line", 48, 70, 4, 4, 2],
      ["key", 55, 70, 10, 4, 2],
      ["line", 68, 70, 4, 4, 2],
    ],
    grid: [0, 1, 2, 3].flatMap((index): Shape[] => {
      const x = 22 + (index % 2) * 40;
      const y = 4 + Math.floor(index / 2) * 37;
      return [
        [index ? "box" : "on", x, y, 36, 33],
        ["hole", x + 12, y + 5, 12, 12, 6],
        ["text", x + 8, y + 21, 20, 4],
        ["line", x + 11, y + 27, 14, 2],
      ];
    }),
    list: rows(3, (y) => [
      ["hole", 20, y - 5, 10, 10, 5],
      ["text", 36, y - 5, 26, 4],
      ["line", 36, y + 2, 44, 3],
    ]),
    tabs: [
      ["hole", 8, 20, 104, 22, 7],
      ["on", 36, 23, 25, 16, 5],
      ...[14, 41, 67, 91].map((x): Shape => ["text", x, 29, 15, 4]),
      ["line", 10, 50, 78, 3],
      ["line", 10, 56, 50, 3],
    ],
    pair: [
      ["box", 8, 16, 36, 46],
      ["hole", 19, 22, 14, 14, 7],
      ["text", 14, 42, 24, 4],
      ["line", 17, 50, 18, 3],
      ["arrow", 47, 39],
      ["on", 64, 6, 48, 66, 7],
      ["hole", 77, 13, 22, 22, 11],
      ["text", 73, 42, 30, 5],
      ["line", 76, 52, 24, 3],
      ["line", 76, 59, 24, 3],
    ],
    poster: [
      ["on", 28, 2, 64, 74, 4],
      ["hole", 39, 8, 42, 28, 14],
      ["key", 35, 40, 13, 3],
      ["line", 52, 40, 13, 3],
      ["line", 69, 40, 13, 3],
      ["text", 35, 47, 34, 7, 2],
      ["line", 35, 58, 30, 3],
      ["text", 35, 64, 9, 6, 2],
      ["text", 50, 64, 16, 6, 2],
    ],
  },
  limits: {
    list: [
      ["line", 14, 28, 92, 1, 0],
      ["line", 14, 49, 92, 1, 0],
      ...[17, 38, 59].flatMap((y): Shape[] => [
        ["hole", 14, y - 4, 8, 8, 2],
        ["line", 27, y - 2, 36, 4],
        ["key", 88, y - 3, 18, 6],
      ]),
    ],
    inline: [
      ...AROUND,
      ["text", 14, 36, 28, 6],
      ["on", 52, 30, 23, 18, 9],
      ["on", 79, 30, 27, 18, 9],
      ["text", 59, 37, 9, 4],
      ["text", 86, 37, 13, 4],
    ],
  },
  periods: {
    tiles: repeat(4, 0, (index, tone) => [
      tone,
      12 + (index % 2) * 50,
      8 + Math.floor(index / 2) * 33,
      46,
      29,
    ]).concat(
      [0, 1, 2, 3].flatMap((index): Shape[] => {
        const x = 35 + (index % 2) * 50;
        const y = 8 + Math.floor(index / 2) * 33;
        return [
          ["line", x - 9, y + 6, 18, 3],
          ["text", x - 12, y + 12, 24, 6],
          ["line", x - 8, y + 21, 16, 2],
        ];
      })
    ),
    list: rows(3, (y) => [
      ["text", 22, y - 5, 22, 4],
      ["line", 22, y + 2, 30, 3],
      ["text", 79, y - 3, 20, 6],
    ]),
    switch: [
      ["hole", 8, 14, 104, 24, 7],
      ["on", 11, 17, 26, 18, 5],
      ...[17, 42, 67, 92].map((x): Shape => ["text", x, 24, 14, 4]),
      ["key", 10, 49, 42, 12, 3],
      ["line", 76, 50, 34, 3],
      ["line", 86, 57, 24, 3],
    ],
    cards: [
      ...repeat(3, 2, (index, tone) => [tone, 8 + index * 36, 16, 32, 50]),
      ...[14, 50, 86].flatMap((x): Shape[] => [
        ["line", x, 28, 14, 3],
        ["text", x, 37, 20, 7],
        ["line", x, 51, 16, 3],
      ]),
      ["key", 84, 11, 24, 9, 4.5],
    ],
    row: [
      ...AROUND,
      ["on", 14, 27, 92, 24],
      ["line", 22, 37, 20, 4],
      ["text", 66, 37, 24, 4],
      ["right", 97, 39],
    ],
    featured: [
      ...repeat(3, -1, (index, tone) => [tone, 10 + index * 34.5, 8, 31, 27]),
      ...[16, 50.5, 85].flatMap((x): Shape[] => [
        ["line", x, 15, 14, 3],
        ["text", x, 22, 19, 5],
      ]),
      ["on", 10, 39, 100, 31, 7],
      ["text", 19, 47, 22, 5],
      ["key", 45, 46, 17, 7, 3.5],
      ["line", 19, 58, 40, 3],
      ["text", 75, 50, 27, 9],
    ],
    strip: strip(4),
  },
  compare: {
    table: [
      ["box", 10, 6, 100, 66],
      ["on", 78, 6, 32, 66],
      ["text", 48, 13, 22, 4],
      ["key", 84, 13, 20, 4],
      ["line", 10, 23, 100, 1, 0],
      ...[34, 47, 60].flatMap((y): Shape[] => [
        ["line", 17, y - 2, 22, 3],
        ["line", 50, y - 2, 16, 3],
        ["text", 86, y - 2, 16, 4],
      ]),
    ],
    inline: [
      [10, 10, 66],
      [10, 31, 84],
      [10, 52, 58],
    ].flatMap(([x, y, width]): Shape[] => [
      ["box", x, y, width, 17, 8.5],
      ["line", x + 8, y + 7, width - 46, 3],
      ["arrow", x + width - 32, y + 8.5],
      ["key", x + width - 19, y + 6, 12, 5],
    ]),
    changes: [
      ["box", 10, 5, 100, 68],
      ["line", 18, 27, 84, 1, 0],
      ["line", 18, 50, 84, 1, 0],
      ...[16, 39, 62].flatMap((y): Shape[] => [
        ["line", 18, y - 2, 28, 3],
        ["line", 55, y - 2, 8, 4],
        ["arrow", 67, y],
        ["key", 84, y - 5, 18, 10, 3],
      ]),
    ],
  },
  strategy: {
    cards: rows(2, (y, first) => [...radio(22, y, first), ...words(37, y, 34)]),
    list: rows(2, (y, first) => [
      ...words(22, y, 34),
      ...(first ? ([["tick", 93, y]] as Shape[]) : []),
    ]),
    tiles: [
      ...repeat(2, 0, (index, tone) => [tone, 10 + index * 52, 12, 48, 54, 7]),
      ...[18, 70].flatMap((x): Shape[] => [
        ["line", x, 21, 22, 3],
        ["text", x, 30, 30, 10, 3],
        ["line", x, 48, 32, 3],
        ["line", x, 55, 22, 3],
      ]),
    ],
    strip: strip(2),
  },
  addons: {
    sliders: [26, 60].flatMap((y, index): Shape[] => {
      const x = index ? 34 : 62;
      return [
        ["line", 12, y - 14, 34, 4],
        ["text", 92, y - 14, 16, 4],
        ["hole", 12, y - 2, 96, 5, 2.5],
        ["key", 12, y - 2, x - 12, 5, 2.5],
        ["text", x - 6, y - 5.5, 12, 12, 6],
      ];
    }),
    stepper: [
      ["box", 8, 20, 104, 38],
      ["text", 17, 32, 28, 4],
      ["line", 17, 41, 22, 3],
      ["hole", 52, 30, 18, 18, 5],
      ["line", 57, 38, 8, 2, 1],
      ["text", 75, 36, 7, 7, 2],
      ["on", 87, 30, 18, 18, 5],
      ["key", 92, 38, 8, 2, 1],
      ["key", 95, 35, 2, 8, 1],
    ],
    cards: [
      ...repeat(3, 1, (index, tone) => [tone, 8 + index * 36, 14, 32, 50]),
      ...[24, 60, 96].flatMap((x): Shape[] => [
        ["line", x - 8, 23, 16, 3],
        ["text", x - 11, 32, 22, 10, 3],
        ["line", x - 9, 49, 18, 3],
      ]),
    ],
    strip: strip(3),
  },
  amount: {
    field: [
      ["ghost", 12, 4, 96, 17],
      ["hole", 18, 8, 9, 9, 3],
      ["line", 33, 10, 30, 4],
      ["on", 12, 27, 96, 22],
      ["text", 20, 35, 24, 6],
      ["line", 92, 35, 7, 6],
      ...repeat(3, -1, (index, tone) => [tone, 12 + index * 33, 56, 30, 15]),
      ...[20, 53, 86].map((x): Shape => ["line", x, 62, 14, 3]),
    ],
    hero: [
      ["line", 43, 5, 34, 3],
      ["text", 34, 14, 42, 19, 4],
      ["key", 81, 20, 8, 13, 3],
      ["box", 36, 39, 48, 12, 6],
      ["line", 44, 44, 32, 3],
      ...repeat(4, 0, (index, tone) => [tone, 12 + index * 24.7, 57, 22, 16]),
      ...[18, 42.7, 67.4, 92.1].map((x): Shape => ["text", x, 63, 10, 4]),
    ],
    strip: [
      ["text", 8, 2, 40, 13, 3],
      ...strip(4, false),
      ["line", 8, 64, 34, 4],
      ["text", 94, 64, 18, 4],
    ],
  },
  delivery: {
    row: [
      ["box", 10, 12, 100, 54],
      ["hole", 18, 21, 10, 10, 3],
      ["line", 35, 21, 64, 3],
      ["line", 35, 28, 46, 3],
      ["on", 18, 46, 11, 11, 3],
      ["text", 35, 49, 48, 4],
    ],
    tiles: [
      ...repeat(2, 0, (index, tone) => [tone, 10 + index * 52, 10, 48, 58, 7]),
      ...[18, 70].flatMap((x, index): Shape[] => [
        [index ? "line" : "key", x, 19, 12, 12, 4],
        ["text", x, 41, 26, 5],
        ["line", x, 51, 32, 3],
        ["line", x, 57, 22, 3],
      ]),
    ],
    strip: strip(2),
  },
  promo: {
    field: [
      ...AROUND,
      ["hole", 10, 28, 66, 22],
      ["line", 18, 37, 36, 4],
      ["on", 80, 28, 30, 22],
      ["text", 87, 37, 16, 4],
    ],
    row: [
      ...AROUND,
      ["box", 10, 28, 100, 22],
      ["text", 18, 37, 28, 4],
      ["key", 70, 37, 24, 4],
      ["right", 101, 39],
    ],
  },
  balance: {
    checkbox: [
      ...AROUND,
      ["on", 10, 26, 100, 26],
      ["hole", 17, 33, 12, 12, 3],
      ["key", 20, 36, 6, 6, 1.5],
      ["hole", 35, 32, 14, 14, 4],
      ["text", 56, 33, 34, 4],
      ["line", 56, 41, 24, 3],
    ],
    switch: [
      ...AROUND,
      ["box", 10, 26, 100, 26],
      ["text", 18, 33, 38, 4],
      ["line", 18, 41, 26, 3],
      ["key", 77, 32, 26, 14, 7],
      ["hole", 91, 34, 10, 10, 5],
    ],
  },
  methods: {
    select: [
      ["line", 12, 18, 34, 3],
      ["on", 12, 27, 96, 26],
      ["hole", 20, 34, 12, 12, 3],
      ["text", 39, 38, 36, 4],
      ["updown", 98, 40],
    ],
    row: [
      ...AROUND,
      ["box", 10, 27, 100, 24],
      ["line", 18, 37, 26, 4],
      ["key", 58, 35, 8, 8, 2],
      ["text", 70, 37, 22, 4],
      ["right", 101, 39],
    ],
    list: rows(3, (y, first) => [
      ...radio(20, y, first),
      ["hole", 34, y - 4, 10, 8, 2],
      ["text", 50, y - 2, 34, 4],
    ]),
    grid: [
      ["on", 10, 18, 100, 19, 4],
      ["key", 40, 24, 8, 7, 2],
      ["text", 53, 25.5, 26, 4],
      ["box", 10, 41, 48, 19, 4],
      ["hole", 18, 47, 8, 7, 2],
      ["text", 31, 48.5, 18, 4],
      ["box", 62, 41, 48, 19, 4],
      ["hole", 70, 47, 8, 7, 2],
      ["text", 83, 48.5, 18, 4],
    ],
    tiles: [
      ...repeat(2, 0, (index, tone) => [tone, 10 + index * 52, 5, 48, 41, 7]),
      ["key", 18, 12, 12, 10, 3],
      ["hole", 70, 12, 12, 10, 3],
      ["text", 18, 36, 28, 4],
      ["text", 70, 36, 20, 4],
      ["box", 10, 50, 100, 23, 7],
      ["hole", 18, 57, 12, 10, 3],
      ["text", 37, 60, 34, 4],
    ],
    strip: strip(3),
  },
  summary: {
    inline: [
      WINDOW,
      ["ghost", 33, 11, 54, 12],
      ["ghost", 33, 27, 54, 12],
      ["key", 33, 43, 54, 12, 4],
    ],
    sticky: [
      WINDOW,
      ["ghost", 33, 11, 54, 12],
      ["ghost", 33, 27, 54, 12],
      ["ghost", 33, 43, 54, 9],
      ["line", 26, 54, 68, 1, 0],
      ["key", 33, 59, 54, 11, 4],
    ],
    bar: [
      WINDOW,
      ["ghost", 33, 11, 54, 12],
      ["ghost", 33, 27, 54, 12],
      ["ghost", 33, 43, 54, 9],
      ["line", 26, 54, 68, 1, 0],
      ["text", 32, 60, 18, 4],
      ["line", 32, 67, 14, 3],
      ["key", 56, 59, 32, 12, 4],
    ],
  },
  divider: {
    line: [
      ["ghost", 14, 8, 92, 22],
      ["key", 14, 38, 92, 2, 1],
      ["ghost", 14, 48, 92, 22],
    ],
    space: [
      ["ghost", 14, 8, 92, 22],
      ["gap", 60, 39],
      ["ghost", 14, 48, 92, 22],
    ],
  },
};

/** Nothing for a view that draws nothing (`hidden`) or that this Core does not know. */
export function viewDrawing(
  type: CheckoutBlockType,
  view: string,
  screen?: CheckoutScenario
): Shape[] {
  if (type === "addons" && view === "sliders" && screen === "addon") return PACKAGES;
  return (VIEWS[type] as Record<string, Shape[]> | undefined)?.[view] || [];
}

const PHONE: Shape = ["hole", 38, 4, 44, 70, 8];
const MONITOR: Shape[] = [
  ["hole", 12, 4, 96, 60, 6],
  ["ghost", 52, 66, 16, 4, 0],
  ["ghost", 44, 70, 32, 3, 1.5],
];

/** How a window opens on each device, one drawing per window kind. */
const WINDOWS: Record<"window" | "desktop", Record<string, Shape[]>> = {
  window: {
    sheet: [
      PHONE,
      ["on", 38, 38, 44, 36, 8],
      ["line", 55, 42, 10, 2, 1],
      ["text", 44, 49, 22, 4],
      ["key", 44, 63, 32, 6, 3],
    ],
    center: [
      PHONE,
      ["on", 43, 21, 34, 36, 5],
      ["text", 48, 27, 18, 4],
      ["line", 48, 35, 24, 3],
      ["key", 48, 46, 24, 6, 3],
    ],
    page: [
      PHONE,
      ["on", 38, 4, 44, 70, 8],
      ["text", 45, 12, 22, 5],
      ["line", 45, 23, 30, 3],
      ["line", 45, 30, 24, 3],
      ["key", 45, 62, 30, 6, 3],
    ],
  },
  desktop: {
    sheet: [
      ...MONITOR,
      ["on", 38, 32, 44, 32, 5],
      ["line", 55, 35, 10, 2, 1],
      ["text", 44, 41, 20, 4],
      ["key", 44, 54, 32, 5, 2.5],
    ],
    center: [
      ...MONITOR,
      ["on", 42, 14, 36, 40, 5],
      ["text", 48, 20, 18, 4],
      ["line", 48, 28, 24, 3],
      ["key", 48, 44, 24, 5, 2.5],
    ],
    page: [
      ...MONITOR,
      ["on", 12, 4, 96, 60, 6],
      ["text", 42, 12, 24, 4],
      ["line", 42, 21, 36, 3],
      ["line", 42, 28, 28, 3],
      ["key", 42, 52, 36, 5, 2.5],
    ],
    wide: [
      ...MONITOR,
      ["on", 17, 9, 53, 50, 4],
      ["text", 23, 15, 22, 4],
      ["line", 23, 24, 40, 3],
      ["line", 23, 31, 32, 3],
      ["on", 73, 9, 30, 50, 4],
      ["text", 78, 15, 14, 4],
      ["line", 78, 24, 20, 3],
      ["key", 78, 49, 20, 5, 2.5],
    ],
    split: [
      ...MONITOR,
      ["on", 19, 10, 82, 48, 4],
      ["hole", 27, 15, 26, 22, 11],
      ["text", 25, 42, 26, 6, 2],
      ["line", 25, 51, 18, 3],
      ["line", 60, 10, 1, 48, 0],
      ["line", 66, 17, 29, 1, 0],
      ["key", 66, 18, 9, 10, 0],
      ["line", 66, 28, 29, 1, 0],
      ["line", 66, 36, 29, 1, 0],
      ["key", 66, 47, 29, 6, 0],
    ],
  },
};

/** The shop on the left and its purchase window on the right: alike, or of its own character. */
const SHOP: Shape[] = [
  ["hole", 10, 5, 46, 68, 8],
  ["text", 17, 12, 20, 4],
  ["box", 17, 21, 32, 13],
  ["box", 17, 38, 32, 13],
  ["line", 17, 58, 32, 8, 4],
];
const WINDOW_STYLES: Record<string, Shape[]> = {
  theme: [
    ...SHOP,
    ["on", 64, 5, 46, 68, 8],
    ["text", 71, 12, 20, 4],
    ["box", 71, 21, 32, 13],
    ["box", 71, 38, 32, 13],
    ["key", 71, 58, 32, 8, 4],
  ],
  special: [
    ...SHOP,
    ["on", 64, 5, 46, 68, 0],
    ["text", 71, 12, 28, 9, 1],
    ["line", 64, 28, 46, 1, 0],
    ["line", 71, 33, 18, 3],
    ["line", 64, 41, 46, 1, 0],
    ["line", 71, 46, 24, 3],
    ["line", 64, 54, 46, 1, 0],
    ["key", 71, 59, 32, 8, 0],
  ],
};
/** «As in the theme» or «Special style» of a template. */
export function windowStyleDrawing(mode: string): Shape[] {
  return WINDOW_STYLES[mode] || [];
}

export function windowDrawing(device: "window" | "desktop", kind: string): Shape[] {
  return WINDOWS[device][kind] || [];
}
