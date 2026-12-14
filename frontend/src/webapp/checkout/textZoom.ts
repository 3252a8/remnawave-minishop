/**
 * How much larger the phone draws text than the page asks for. The Android
 * WebView multiplies every font by the system's setting and tells nobody: sizes
 * counted to fit a place (a poster's name, a price in a narrow cell) then do not
 * fit it. The window divides them by this number and lets crowded rows stack.
 */

/** From here on rows that hold several things in a line give each its own. */
const LARGE = 1.15;
/** And from here on even a name and the tag beside it. */
const HUGE = 1.6;
const SAMPLE = "0000000000";
// Chromium on Windows can resolve generic monospace to different faces for a
// detached canvas and a DOM span, reporting zoom even at the default text size.
const FONT = "100px system-ui";

function textZoom(node: HTMLElement): number {
  const context = document.createElement("canvas").getContext("2d");
  if (!context) return 1;
  context.font = FONT;
  const asked = context.measureText(SAMPLE).width;
  const probe = document.createElement("span");
  probe.setAttribute("aria-hidden", "true");
  probe.style.cssText = `position:absolute;visibility:hidden;white-space:pre;letter-spacing:0;font:${FONT}`;
  probe.textContent = SAMPLE;
  node.append(probe);
  const drawn = probe.offsetWidth;
  probe.remove();
  return asked > 0 && drawn > 0 ? drawn / asked : 1;
}

export function measureTextZoom(body: HTMLElement): (() => void) | undefined {
  const host = body.closest<HTMLElement>(".dialog-card")?.parentElement;
  if (!host) return;
  const zoom = textZoom(body);
  if (Math.abs(zoom - 1) < 0.04) return;
  host.style.setProperty("--co-text-zoom", zoom.toFixed(3));
  if (zoom >= LARGE) host.setAttribute("data-large-text", zoom >= HUGE ? "huge" : "");
  return () => {
    host.style.removeProperty("--co-text-zoom");
    host.removeAttribute("data-large-text");
  };
}
