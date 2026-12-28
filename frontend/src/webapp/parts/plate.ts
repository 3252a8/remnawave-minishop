/** What a plate holds: the numbers in cells under a name, and the little bars at their end. */

export type PlateCell = {
  key: string;
  label: string;
  value: string;
  /** What the purchase leads to: in the window's colour. */
  next?: boolean;
  /** A row of its own under the others. */
  wide?: boolean;
};

export type PlateBar = {
  /** 0 to 1. */
  height: number;
  /** `on`: in the scale's colour, `had`: there before, `off`: an empty place. */
  state: "on" | "had" | "off";
};
export type PlateScale = {
  bars: readonly PlateBar[];
  /** #rrggbb of the bars that are on; empty: the window's own. */
  color: string;
};
