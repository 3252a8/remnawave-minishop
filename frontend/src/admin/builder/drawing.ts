/**
 * Schematic drawings for the choice cards: plain data for one SVG canvas of
 * 120 × 78, drawn by BuilderDrawing. The tone says what a shape is; `on` and
 * `key` are the chosen part, the only one that takes the accent colour.
 */
export const DRAWING_WIDTH = 120;
export const DRAWING_HEIGHT = 78;

export type BoxTone =
  | "box" // a card, a field, a tile
  | "on" // the chosen one of them
  | "ghost" // what stands around the block
  | "hole" // a track or a picture inside a card
  | "text" // a name or a price
  | "line" // smaller words
  | "key"; // what this view is about
export type Glyph = "arrow" | "right" | "tick" | "updown" | "gap";
export type Shape =
  | readonly [tone: BoxTone, x: number, y: number, width: number, height: number, radius?: number]
  | readonly [glyph: Glyph, x: number, y: number];
