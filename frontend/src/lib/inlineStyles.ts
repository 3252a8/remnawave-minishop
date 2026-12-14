/**
 * Adds styles that came as text inside a lazily loaded chunk, once per page.
 *
 * They go before the sheet with the id `before`, or before every sheet: a chunk
 * that arrives late must not outrank the styles that would have come after it in
 * the bundle's own sheet, nor the theme's.
 */
export function installInlineStyles(id: string, css: string, before = ""): void {
  if (document.getElementById(id)) return;
  const style = document.createElement("style");
  style.id = id;
  style.textContent = css;
  const next = before ? document.getElementById(before) : null;
  if (next) next.before(style);
  else document.head.prepend(style);
}
