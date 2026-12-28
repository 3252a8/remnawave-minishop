/**
 * The drawings of the choice cards of «Home» (BuilderDrawing, a canvas of 120 × 78):
 * the widths of a block on the grid of six columns, the variants of the blocks, the
 * layouts of the buttons and the place of the blocks on the screen.
 */
import type { Shape } from "../../../builder/drawing";

/** A block among its neighbours: `share` of six columns, the rest of the row ghosts. */
function widthOf(share: number): Shape[] {
  const inner = 104;
  const width = (inner - 4 * 0) * (share / 6);
  const shapes: Shape[] = [["on", 8, 22, Math.round(width - (share < 6 ? 2 : 0)), 34, 6]];
  if (share < 6) {
    const left = 8 + Math.round(width) + 2;
    const rest = 8 + inner - left;
    // The neighbours that stand beside it in the same row.
    if (share === 2) {
      const third = Math.round((rest - 2) / 2);
      shapes.push(["ghost", left, 22, third, 34, 6], ["ghost", left + third + 2, 22, third, 34, 6]);
    } else shapes.push(["ghost", left, 22, rest, 34, 6]);
  }
  return shapes;
}

export const WIDTH_DRAWINGS: Record<string, Shape[]> = {
  "6": widthOf(6),
  "4": widthOf(4),
  "3": widthOf(3),
  "2": widthOf(2),
};

const card = (y: number, height: number): Shape => ["box", 10, y, 100, height, 7];

/** The variants of the blocks, by `<block>.<variant>`. */
export const VARIANT_DRAWINGS: Record<string, Shape[]> = {
  "logo.center": [
    ["key", 48, 14, 24, 24, 12],
    ["text", 36, 46, 48, 8],
    ["line", 44, 58, 32, 5],
  ],
  "logo.left": [
    ["key", 12, 14, 24, 24, 12],
    ["text", 12, 46, 48, 8],
    ["line", 12, 58, 32, 5],
  ],
  "logo.big": [
    ["key", 38, 6, 44, 44, 22],
    ["text", 30, 56, 60, 10],
  ],
  "hero.glass": [card(10, 58), ["hole", 30, 52, 60, 8, 4], ["key", 46, 18, 28, 32, 14]],
  "hero.picture": [card(10, 58), ["key", 20, 18, 80, 42, 6]],
  "hero.own": [card(10, 58), ["ghost", 34, 20, 52, 38, 6], ["right", 60, 39]],
  "subscription.card": [
    card(14, 50),
    ["key", 18, 22, 8, 8, 4],
    ["text", 30, 22, 50, 8],
    ["line", 18, 38, 70, 6],
    ["hole", 18, 50, 84, 8, 4],
  ],
  "subscription.line": [
    card(27, 24),
    ["key", 17, 34, 10, 10, 5],
    ["text", 32, 35, 34, 8],
    ["line", 72, 36, 12, 6],
    ["box", 89, 32, 14, 14, 4],
  ],
  "subscription.ticket": [
    card(16, 46),
    ["text", 18, 24, 40, 9],
    ["line", 18, 38, 30, 5],
    ["line", 76, 20, 1, 38, 0],
    ["ghost", 71, 11, 10, 10, 5],
    ["ghost", 71, 57, 10, 10, 5],
    ["key", 84, 30, 18, 18, 4],
  ],
  "subscription.ring": [
    card(10, 58),
    ["key", 17, 17, 44, 44, 22],
    ["hole", 23, 23, 32, 32, 16],
    ["line", 27, 27, 24, 24, 12],
    ["hole", 32, 32, 14, 14, 7],
    ["text", 68, 28, 34, 8],
    ["line", 68, 42, 26, 6],
  ],
  "subscription.plate": [
    card(10, 58),
    ["key", 18, 18, 22, 26, 5],
    ["key", 44, 18, 22, 26, 5],
    ["text", 18, 52, 36, 7],
    ["box", 90, 48, 12, 12, 4],
  ],
  "subscription.stage": [
    card(20, 50),
    ["key", 66, 8, 34, 44, 17],
    ["hole", 66, 56, 34, 5, 3],
    ["text", 18, 32, 30, 11],
    ["line", 18, 48, 36, 5],
  ],
  "subscription.poster": [card(6, 66), ["key", 14, 10, 92, 34, 6], ["text", 18, 50, 62, 12]],
  "subscription.scale": [
    card(14, 50),
    ["text", 18, 22, 44, 9],
    ["line", 18, 46, 4, 8, 1],
    ["line", 28, 46, 4, 8, 1],
    ["text", 38, 38, 4, 16, 1],
    ...[48, 58, 68, 78, 88, 98].map((x): Shape => ["key", x, 42, 4, 12, 1]),
  ],
  "subscription.compact": [
    card(8, 62),
    ["text", 18, 16, 40, 8],
    ["text", 84, 16, 18, 8],
    ["key", 18, 32, 50, 5, 3],
    ["hole", 68, 32, 34, 5, 3],
    ["line", 18, 48, 28, 6],
    ["box", 70, 45, 32, 14, 4],
  ],
  "traffic.bar": [
    card(22, 34),
    ["line", 18, 30, 40, 6],
    ["text", 74, 30, 28, 6],
    ["key", 18, 44, 52, 5, 3],
    ["hole", 70, 44, 32, 5, 3],
  ],
  "traffic.ring": [
    card(14, 50),
    ["key", 20, 22, 34, 34, 17],
    ["hole", 27, 29, 20, 20, 10],
    ["line", 62, 28, 28, 6],
    ["text", 62, 40, 30, 10],
  ],
  "traffic.num": [card(18, 42), ["line", 18, 26, 44, 6], ["key", 18, 38, 50, 12, 4]],
  "devices.bar": [
    card(22, 34),
    ["line", 18, 30, 40, 6],
    ["text", 78, 30, 24, 6],
    ["key", 18, 44, 56, 5, 3],
    ["hole", 74, 44, 28, 5, 3],
  ],
  "devices.slots": [
    card(22, 34),
    ["line", 18, 30, 40, 6],
    ["key", 18, 42, 14, 7, 3],
    ["key", 35, 42, 14, 7, 3],
    ["key", 52, 42, 14, 7, 3],
    ["hole", 69, 42, 14, 7, 3],
    ["hole", 86, 42, 14, 7, 3],
  ],
  "balance.num": [card(18, 42), ["line", 18, 26, 30, 6], ["key", 18, 38, 54, 12, 4]],
};

// The premium traffic is drawn as the traffic.
for (const variant of ["bar", "ring", "num"])
  VARIANT_DRAWINGS[`premium_traffic.${variant}`] = VARIANT_DRAWINGS[`traffic.${variant}`];

/** The layouts of the group of buttons. */
export const BUTTONS_DRAWINGS: Record<string, Shape[]> = {
  stack: [
    ["on", 14, 10, 92, 16, 6],
    ["box", 14, 31, 92, 16, 6],
    ["box", 14, 52, 92, 16, 6],
  ],
  pair: [
    ["on", 10, 18, 48, 18, 6],
    ["box", 62, 18, 48, 18, 6],
    ["box", 10, 42, 48, 18, 6],
    ["box", 62, 42, 48, 18, 6],
  ],
  main_pair: [
    ["on", 10, 14, 100, 20, 6],
    ["box", 10, 40, 48, 20, 6],
    ["box", 62, 40, 48, 20, 6],
  ],
  icons: [
    ["key", 12, 22, 20, 20, 10],
    ["box", 38, 22, 20, 20, 10],
    ["box", 64, 22, 20, 20, 10],
    ["box", 90, 22, 20, 20, 10],
    ["line", 12, 48, 20, 4],
    ["line", 38, 48, 20, 4],
    ["line", 64, 48, 20, 4],
    ["line", 90, 48, 20, 4],
  ],
  tiles: [
    ["on", 12, 8, 46, 30, 7],
    ["box", 62, 8, 46, 30, 7],
    ["box", 12, 42, 46, 30, 7],
    ["box", 62, 42, 46, 30, 7],
  ],
};

/** Where the blocks stand on the screen. */
export const ALIGN_DRAWINGS: Record<string, Shape[]> = {
  start: [
    ["ghost", 30, 4, 60, 70, 8],
    ["on", 38, 10, 44, 10, 4],
    ["box", 38, 24, 44, 10, 4],
  ],
  center: [
    ["ghost", 30, 4, 60, 70, 8],
    ["on", 38, 27, 44, 10, 4],
    ["box", 38, 41, 44, 10, 4],
  ],
  end: [
    ["ghost", 30, 4, 60, 70, 8],
    ["on", 38, 44, 44, 10, 4],
    ["box", 38, 58, 44, 10, 4],
  ],
};
