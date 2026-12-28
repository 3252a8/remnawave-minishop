/** The points of the screen a place of `css` pixels takes; no picture is drawn for more than three. */
export const screenPoints = (css: number) => css * Math.min(3, globalThis.devicePixelRatio || 1);
