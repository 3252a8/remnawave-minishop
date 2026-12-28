/**
 * What a picture of a block (`blockPictureView.ts`) is drawn on, and what is written over it.
 * A block is one card, a few cards, or a group of rows or tiles: each card has a picture of
 * its own, the parts of a group show one picture together, as the panes of a window do. A
 * block without any surface (links, a plugin's bare words) has it right on the page.
 */
import type { Box, Rgb } from "$lib/appearance/picturePlace";
import { THEME_LAYER } from "$lib/webapp/themeEffectsSdk";

/** Where one picture stands: the box it is placed in and the surfaces it is drawn on. */
export type PictureScene = { frame: HTMLElement; faces: HTMLElement[]; bare: boolean };
/** Red, green, blue (0 to 255) and the share of the colour (0 to 1). */
export type Rgba = readonly [number, number, number, number];
/**
 * A word or a mark over the picture, from the inner edge of the frame; `cover` is what lies
 * between them: a button, a bubble, a chip that lets the picture through. What only hides the
 * picture (a switch, a filled button, a drawing) needs nothing of it: `need` is 0.
 */
export type PictureWord = Box & { ink: Rgba; need: number; cover: Rgba };

const MARKS = 'svg, [role="progressbar"], [data-part="progress"]';
const FIELDS = "input, textarea, select";
/** The names over a group are not a part of its card. */
const CAPTIONS = "h1, h2, h3";
/** Lower than this a surface is a label under words: no card of a block is so low. */
const LABEL = 36;
/** What the picture never lies on nor goes quiet under: layers and pictures of the core. */
const LAYERS = `${THEME_LAYER}, .theme-effect-surface, .sr-only, script, style, template`;

const paint = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
const painted = new Map<string, Rgba>();
/** Any colour of the page as red, green, blue (0 to 255) and its share (0 to 1). */
export function colorOf(color: string): Rgba {
  const known = painted.get(color);
  if (known) return known;
  if (!paint) return [0, 0, 0, 0];
  paint.canvas.width = 1;
  paint.fillStyle = "transparent";
  paint.fillStyle = color;
  paint.fillRect(0, 0, 1, 1);
  const [r, g, b, a] = paint.getImageData(0, 0, 1, 1).data;
  const found = [r, g, b, a / 255] as const;
  if (painted.size > 200) painted.clear();
  painted.set(color, found);
  return found;
}
/** A colour over another one. */
export function over(top: Rgba, under: Rgb): Rgb {
  const share = top[3];
  return [0, 1, 2].map((at) => top[at] * share + under[at] * (1 - share)) as unknown as Rgb;
}

/** One cover over another. */
function covered(top: Rgba, under: Rgba): Rgba {
  const share = top[3] + under[3] * (1 - top[3]);
  if (!share) return under;
  const part = (at: number) => (top[at] * top[3] + under[at] * under[3] * (1 - top[3])) / share;
  return [part(0), part(1), part(2), share];
}

/** Whether an element has a surface of its own: a ground, or a line round it. */
function hasSurface(style: CSSStyleDeclaration): boolean {
  const line = (width: string, color: string) => parseFloat(width) > 0 && colorOf(color)[3] > 0;
  return (
    colorOf(style.backgroundColor)[3] > 0 ||
    style.backgroundImage !== "none" ||
    (line(style.borderTopWidth, style.borderTopColor) &&
      line(style.borderLeftWidth, style.borderLeftColor))
  );
}

/** Drawn and in the flow of its block. */
function stands(node: Element, style: CSSStyleDeclaration): boolean {
  if (style.display === "none" || style.visibility === "hidden" || node.matches(LAYERS))
    return false;
  if (style.display === "contents") return true;
  if (style.position === "absolute" || style.position === "fixed") return false;
  const { width, height } = node.getBoundingClientRect();
  return width > 1 && height > 1;
}
const said = (node: Element) =>
  [...node.childNodes].some((child) => child.nodeType === 3 && child.textContent?.trim());

type Found = { faces: HTMLElement[]; words: boolean };
/** The outermost surfaces inside an element, and whether it has words besides them. */
function look(node: Element): Found {
  const found: Found = { faces: [], words: said(node) || node.matches(`${MARKS}, ${FIELDS}, img`) };
  for (const child of node.children) {
    const style = getComputedStyle(child);
    if (!stands(child, style)) continue;
    if (child instanceof HTMLElement && style.display !== "contents" && hasSurface(style)) {
      found.faces.push(child);
    } else {
      const inner = look(child);
      found.faces.push(...inner.faces);
      found.words ||= inner.words;
    }
  }
  return found;
}

const area = (node: HTMLElement) => node.offsetWidth * node.offsetHeight;
/** Cards of the core or a plugin, not the rows, tiles and columns of one group. */
const isCard = (node: Element) =>
  node.matches('[data-part-base="card"], .card, [data-part^="home."]');

/** The card itself, or what covers it whole with a ground of its own: the print of a poster. */
function coverOf(card: HTMLElement): HTMLElement {
  for (const inner of card.children) {
    if (!(inner instanceof HTMLElement) || inner.matches(LAYERS)) continue;
    if (area(inner) < area(card) * 0.9) continue;
    if (colorOf(getComputedStyle(inner).backgroundColor)[3] > 0.95) return inner;
    const deeper = coverOf(inner);
    if (deeper !== inner) return deeper;
  }
  return card;
}

function sceneOf(part: HTMLElement): PictureScene[] {
  const style = getComputedStyle(part);
  if (!stands(part, style)) return [];
  if (style.display === "contents")
    return [...part.children].flatMap((child) =>
      child instanceof HTMLElement ? sceneOf(child) : []
    );
  if (hasSurface(style)) {
    const face = coverOf(part);
    return [{ frame: face, faces: [face], bare: false }];
  }
  const { faces, words } = look(part);
  if (!faces.length) return words ? [{ frame: part, faces: [part], bare: true }] : [];
  // A button among bare words is not their card, nor is the label a word on the page has.
  const largest = Math.max(...faces.map(area));
  const small = faces.reduce((sum, face) => sum + area(face), 0) < area(part) * 0.4;
  if ((words && small) || faces.every((face) => face.offsetHeight < LABEL))
    return [{ frame: part, faces: [part], bare: true }];
  const parts = faces.filter((face) => area(face) > largest * 0.2);
  if (parts.length === 1 || parts.every(isCard))
    return parts.map((face) => ({ frame: face, faces: [face], bare: false }));
  return [{ frame: part, faces: parts, bare: false }];
}

/** Blocks of cards of different kinds, none of them the main one. */
const MIXED = '[data-block="banners"], [data-block="offers"]';

/**
 * The scenes of a cell: of its block, without the names over it, and without what only stands
 * beside it there: a plugin's block, the balance over the subscription, the way to the admin.
 */
export function scenesOf(cell: HTMLElement): PictureScene[] {
  const plugin = cell.matches('[data-block^="plugin."]');
  const found = [...cell.children].flatMap((part) => {
    if (!(part instanceof HTMLElement) || part.matches(CAPTIONS)) return [];
    if (part.matches(".extension-content") && !plugin) return [];
    return sceneOf(part).map((scene) => ({ ...scene, part: scene.frame.dataset.part }));
  });
  if (plugin || cell.matches(MIXED) || found.length < 2) return found;
  const main = found.reduce((a, b) => (area(b.frame) > area(a.frame) ? b : a));
  return found.filter((scene) => scene.part === main.part);
}

/** The ground of a scene as a colour: what is behind its words without the picture. */
export function groundOf({ faces: [face], bare }: PictureScene): Rgb {
  const style = getComputedStyle(face);
  const named = (name: string) => colorOf(style.getPropertyValue(name).trim() || "transparent");
  const page = over(named("--bg"), [0, 0, 0]);
  if (bare) return page;
  return over(colorOf(style.backgroundColor), over(named("--panel"), page));
}

/** The words, the marks and the fields of a scene the picture is seen under. */
export function wordsOf({ frame, faces }: PictureScene): PictureWord[] {
  const out: PictureWord[] = [];
  const box = frame.getBoundingClientRect();
  // A screen that comes in may be scaled meanwhile.
  const scale = box.width / frame.offsetWidth || 1;
  type Over = { style: CSSStyleDeclaration; cover: Rgba; opacity: number; area?: DOMRect };
  const areas = new Set<string>();
  const add = (own: DOMRect, { style, cover, opacity, area }: Over, need: number) => {
    const rect = area ?? own;
    if (rect.width < 1 || rect.height < 1) return;
    if (area) {
      const said = [area.top, area.left, style.color, opacity, cover, need].join();
      if (areas.has(said)) return;
      areas.add(said);
    }
    const [r, g, b, a] = colorOf(style.color);
    out.push({
      left: (rect.left - box.left) / scale - frame.clientLeft,
      top: (rect.top - box.top) / scale - frame.clientTop,
      right: (rect.right - box.left) / scale - frame.clientLeft,
      bottom: (rect.bottom - box.top) / scale - frame.clientTop,
      ink: [r, g, b, a * opacity],
      need,
      cover,
    });
  };
  const range = document.createRange();
  const visit = (node: Element, state: Over) => {
    const { style } = state;
    if (node.matches(MARKS)) return add(node.getBoundingClientRect(), state, 3);
    if (node.matches(FIELDS)) add(node.getBoundingClientRect(), state, 4.5);
    const size = parseFloat(style.fontSize);
    const large = size >= 24 || (size >= 18.66 && Number(style.fontWeight) >= 700);
    for (const child of node.childNodes) {
      if (child.nodeType === Node.TEXT_NODE && child.textContent?.trim()) {
        range.selectNodeContents(child);
        for (const rect of range.getClientRects()) add(rect, state, large ? 3 : 4.5);
      } else if (child instanceof Element && !child.matches(LAYERS)) {
        const own = getComputedStyle(child);
        if (own.display === "none" || own.visibility === "hidden") continue;
        const cover = covered(colorOf(own.backgroundColor), state.cover);
        // What has a ground of its own reads by it, a drawing by itself.
        if (cover[3] >= 0.8 || child.matches("img, canvas, video"))
          add(child.getBoundingClientRect(), state, 0);
        else {
          const opacity = state.opacity * Number(own.opacity);
          // What scrolls in a card (a conversation) may be read at any place of its window.
          const scrolls =
            /auto|scroll/.test(own.overflowY) && child.scrollHeight > child.clientHeight + 1;
          const area = state.area ?? (scrolls ? child.getBoundingClientRect() : undefined);
          visit(child, { style: own, cover, opacity, area });
        }
      }
    }
  };
  for (const face of faces)
    visit(face, { style: getComputedStyle(face), cover: [0, 0, 0, 0], opacity: 1 });
  return out;
}
