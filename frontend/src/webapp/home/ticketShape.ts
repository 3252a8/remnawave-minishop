/**
 * The outline of a ticket (the subscription's and the promo code's): the card's own round corners with
 * two notches where the stub is torn off. The notches are real: the card is cut along the
 * outline, so its ground, its glass and its content end there and the page shows through;
 * the line of the border goes round them, and the shadow and the halo of an outline, which a
 * cut card cannot have, are drawn along the same outline under it. The card's box depends on
 * its words and on the theme, so it is measured. Windows 95 and ASCII have no notches: their
 * edge is a drawn frame, and the stub is told by its line alone.
 */
const NOTCH = 9;
const SVG = "http://www.w3.org/2000/svg";

export type TicketBox = {
  width: number;
  height: number;
  /** The corners from the top left, clockwise. */
  radius: readonly [number, number, number, number];
  /** Where the stub begins, from the left («x») or from the top («y»). */
  tear: number;
  axis: "x" | "y";
};

/** The outline as a path: clockwise from the end of the top left corner. */
export function ticketPath({ width: w, height: h, radius, tear, axis }: TicketBox): string {
  const most = Math.min(w, h) / 2;
  const [a, b, c, d] = radius.map((value) => Math.max(0, Math.min(value, most)));
  const n = NOTCH;
  const corner = (r: number, x: number, y: number) => (r ? `A${r} ${r} 0 0 1 ${x} ${y}` : "");
  /** A notch is an arc the other way round. */
  const notch = (x: number, y: number) => `A${n} ${n} 0 0 0 ${x} ${y}`;
  const along = axis === "x";
  return [
    `M${a} 0`,
    along ? `H${tear - n}${notch(tear + n, 0)}` : "",
    `H${w - b}${corner(b, w, b)}`,
    along ? "" : `V${tear - n}${notch(w, tear + n)}`,
    `V${h - c}${corner(c, w - c, h)}`,
    along ? `H${tear + n}${notch(tear - n, h)}` : "",
    `H${d}${corner(d, 0, h - d)}`,
    along ? "" : `V${tear + n}${notch(0, tear - n)}`,
    `V${a}${corner(a, a, 0)}Z`,
  ].join("");
}

function element(name: string, attributes: Record<string, string>, parent: Element): SVGElement {
  const node = document.createElementNS(SVG, name);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  parent.append(node);
  return node;
}

/** The outer shadows of a computed `box-shadow` as filters: a cut shape casts no box shadow. */
export function dropShadows(boxShadow: string): string {
  if (!boxShadow || boxShadow === "none") return "";
  return boxShadow
    .split(/,(?![^(]*\))/)
    .map((part) => /^(.+?) (-?[\d.]+px) (-?[\d.]+px) ([\d.]+px) -?[\d.]+px$/.exec(part.trim()))
    .filter((part) => part !== null)
    .map(([, color, x, y, blur]) => `drop-shadow(${x} ${y} ${blur} ${color})`)
    .join(" ");
}

let count = 0;

/** Attached to the ticket of the subscription. */
export const ticketShape = (content: HTMLElement) =>
  cutTicket(content, ".home-sub-card", ".home-ticket-stub");

/**
 * Attached to the content of a card: cuts the card where its stub begins and keeps the cut
 * as the card changes.
 */
export function cutTicket(
  content: HTMLElement,
  cardSelector: string,
  stubSelector: string
): (() => void) | undefined {
  const card = content.closest<HTMLElement>(cardSelector);
  const cell = card?.parentElement;
  if (!card || !cell) return;
  const id = `home-ticket-${(count += 1)}`;
  const layer = (name: string) => {
    const svg = document.createElementNS(SVG, "svg");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("class", name);
    svg.style.cssText = "position:absolute;overflow:visible;pointer-events:none;";
    return svg;
  };
  // Under the card, outside of it: the shadow and the halo, without what the card covers.
  const under = layer("home-ticket-shade");
  const hole = element("mask", { id, maskUnits: "userSpaceOnUse" }, under);
  const everywhere = element("rect", { fill: "#fff" }, hole);
  const inside = element("path", { fill: "#000" }, hole);
  const shaded = element("g", { mask: `url(#${id})` }, under);
  const shade = element("path", { fill: "#000" }, shaded);
  const halo = element("path", { fill: "none" }, shaded);
  card.before(under);
  // In the card: its line along the notches, over the ground and under the words.
  const over = layer("home-ticket-line");
  over.style.inset = "0";
  const line = element("path", { fill: "none" }, over);
  card.append(over);

  let drawn = "";
  let stopped = false;
  function draw() {
    // A change seen in the last frame of the ticket must not cut the card of the next view.
    if (stopped) return;
    const framed = card!.closest('[data-look-surface="win95"], [data-look-surface="ascii"]');
    const stub = framed ? null : content.querySelector<HTMLElement>(stubSelector);
    const box = card!.getBoundingClientRect();
    const style = getComputedStyle(card!);
    if (!box.width || !box.height) return;
    const width = card!.offsetWidth;
    const height = card!.offsetHeight;
    const place = stub?.getBoundingClientRect();
    const axis = place && place.left - box.left > 24 ? "x" : "y";
    const radii = [
      style.borderTopLeftRadius,
      style.borderTopRightRadius,
      style.borderBottomRightRadius,
      style.borderBottomLeftRadius,
    ].map(parseFloat) as [number, number, number, number];
    const tear = place ? (axis === "x" ? place.left - box.left : place.top - box.top) : 0;
    const own = getComputedStyle(cell!);
    const edge = Math.max(
      parseFloat(style.borderTopWidth) || 0,
      parseFloat(own.getPropertyValue("--block-outline-width")) || 0
    );
    const outline = cell!.hasAttribute("data-outline")
      ? parseFloat(own.getPropertyValue("--block-halo")) || 0
      : 0;
    const shadow = dropShadows(style.boxShadow);
    const color = style.borderTopColor;
    const [left, top] = [card!.offsetLeft, card!.offsetTop];
    const sizes = [width, height, ...radii, tear, edge, outline, left, top];
    const key = [axis, shadow, color, ...sizes].join();
    if (key === drawn) return;
    drawn = key;
    // Without a stub the card is a card again, with its own shadow.
    const path = place ? ticketPath({ width, height, radius: radii, tear, axis }) : "";
    card!.style.clipPath = path && `path("${path}")`;
    under.style.display = over.style.display = path ? "" : "none";
    under.style.left = `${left}px`;
    under.style.top = `${top}px`;
    for (const svg of [under, over]) {
      svg.setAttribute("width", String(width));
      svg.setAttribute("height", String(height));
    }
    const room = 120;
    for (const [name, value] of [
      ["x", -room],
      ["y", -room],
      ["width", width + 2 * room],
      ["height", height + 2 * room],
    ] as const) {
      hole.setAttribute(name, String(value));
      everywhere.setAttribute(name, String(value));
    }
    for (const node of [inside, shade, halo, line]) node.setAttribute("d", path);
    shade.style.filter = shadow;
    shade.style.display = shadow ? "" : "none";
    halo.style.stroke = `color-mix(in srgb, ${color} 22%, transparent)`;
    halo.style.strokeWidth = String(outline * 2);
    line.style.stroke = color;
    line.style.strokeWidth = String(edge * 2);
  }
  draw();
  const sizes = new ResizeObserver(draw);
  for (const node of [card, cell, content]) sizes.observe(node);
  const shell = card.closest(".app-shell");
  const looks = new MutationObserver(() => requestAnimationFrame(draw));
  const attributeFilter = [
    "class",
    "style",
    "data-join",
    "data-outline",
    "data-material",
    "data-look-surface",
  ];
  for (const node of [shell, document.documentElement, cell])
    if (node) looks.observe(node, { attributes: true, attributeFilter });
  // The stub comes and goes with the state of the subscription.
  looks.observe(content, { childList: true, subtree: true });
  return () => {
    stopped = true;
    sizes.disconnect();
    looks.disconnect();
    under.remove();
    over.remove();
    card.style.clipPath = "";
  };
}
