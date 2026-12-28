/**
 * Fits the names of the menu's items into the width there is, whatever their number,
 * language or font (styles/theme-nav.css). The CSS lists the steps, from the roomy layout
 * to the tightest one, as `[data-fit="1"]`, `[data-fit="2"]`, …, and says with
 * `--nav-fit` how many of them the format drawn now has; a menu without it (the core's
 * own) is left alone. The first step where every item stands inside the menu and every
 * name is whole is taken, else the last one.
 */
const LABELS = ".nav-label, .bottom-nav-label";
/** Less than the browser needs to shorten a name, more than its rounding. */
const ROUNDING = 0.05;

/** The room of the menu inside its border and padding. */
function room(nav: HTMLElement): { left: number; right: number } {
  const box = nav.getBoundingClientRect();
  const style = getComputedStyle(nav);
  const side = (name: "Left" | "Right") =>
    (parseFloat(style[`border${name}Width`]) || 0) + (parseFloat(style[`padding${name}`]) || 0);
  return { left: box.left + side("Left"), right: box.right - side("Right") };
}

/** Every item is inside the menu and every name drawn is whole. */
export function navFits(nav: HTMLElement): boolean {
  const { left, right } = room(nav);
  for (const item of Array.from(nav.querySelectorAll<HTMLElement>('[data-part="nav.item"]'))) {
    const box = item.getBoundingClientRect();
    if (!box.width) continue;
    if (box.left < left - 0.5 || box.right > right + 0.5) return false;
    const label = item.querySelector<HTMLElement>(LABELS);
    if (!label || getComputedStyle(label).display === "none") continue;
    const drawn = label.getBoundingClientRect();
    const text = document.createRange();
    text.selectNodeContents(label);
    if (text.getBoundingClientRect().width > drawn.width + ROUNDING) return false;
    if (drawn.top < box.top - 0.5 || drawn.bottom > box.bottom + 0.5) return false;
  }
  return true;
}

/** Takes the first step that fits; the menu carries it as `data-fit`, none for the roomy one. */
export function fitNav(nav: HTMLElement): void {
  nav.removeAttribute("data-fit");
  const steps = Number(getComputedStyle(nav).getPropertyValue("--nav-fit")) || 0;
  for (let step = 1; step <= steps && !navFits(nav); step++)
    nav.setAttribute("data-fit", String(step));
}

/**
 * Attached to a menu: fits it now, before the first paint, and again when the width, the
 * theme's settings, the items, the current one or the fonts change.
 */
export function navFit(nav: HTMLElement): () => void {
  const refit = () => fitNav(nav);
  refit();
  const shell = nav.closest<HTMLElement>(".app-shell");
  const size = new ResizeObserver(refit);
  if (nav.parentElement) size.observe(nav.parentElement);
  const settings = new MutationObserver(refit);
  for (const node of [document.documentElement, shell]) {
    if (node) settings.observe(node, { attributes: true });
  }
  const items = new MutationObserver(refit);
  items.observe(nav, {
    attributeFilter: ["class"],
    characterData: true,
    childList: true,
    subtree: true,
  });
  document.fonts?.addEventListener("loadingdone", refit);
  return () => {
    size.disconnect();
    settings.disconnect();
    items.disconnect();
    document.fonts?.removeEventListener("loadingdone", refit);
  };
}
