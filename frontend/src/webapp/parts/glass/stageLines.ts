/**
 * Thin lines across a stage and a point on one of them. They only decorate: in
 * percents of the stage, from its left top corner.
 */
import type { GlassName } from "$lib/appearance/art/glass.js";

type Line = readonly [x1: number, y1: number, x2: number, y2: number];
export type StageDrawing = {
  lines: readonly Line[];
  dot?: readonly [x: number, y: number, color: string];
};

const RED = "#ff3b4e";
const BLUE = "#3fb8ff";

const RISING: StageDrawing = { lines: [[-3, 89, 103, 12.4]], dot: [84.6, 25.7, RED] };
const FALLING: StageDrawing = { lines: [[-3, 24.8, 103, 74.5]] };
const FROM_ABOVE: StageDrawing = { lines: [[10.3, 0, 100, 62]], dot: [22.3, 8.3, BLUE] };
const GENTLE: StageDrawing = { lines: [[-3, 68, 103, 6.2]] };
const STEEP: StageDrawing = { lines: [[-3, 18.6, 103, 86.8]] };
const AXES: StageDrawing = {
  lines: [
    [50, 0, 50, 12.4],
    [0, 52, 6.2, 52],
    [93.8, 52, 100, 52],
  ],
};

const OWN: Partial<Record<GlassName, StageDrawing>> = {
  crystal: RISING,
  ring: AXES,
  cube: FALLING,
  phones: FROM_ABOVE,
  coin: STEEP,
  gift: GENTLE,
};
const OTHERS = [RISING, FALLING, GENTLE, STEEP];

/** The same object always stands among the same lines. */
export function stageLines(name: GlassName | null): StageDrawing {
  if (!name) return GENTLE;
  return OWN[name] ?? OTHERS[(name.length + name.charCodeAt(0)) % OTHERS.length];
}
