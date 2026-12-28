/**
 * The picture of a block (`lib/theme/blockPicture.ts`) drawn on the card inside its cell: the
 * file for the tone of the shell, loaded before anything is shown, on the side and in the size
 * the owner chose whatever the card holds (`lib/appearance/picturePlace.ts`), quiet under what
 * is written there (`blockPictureCards.ts`), and drawn anew when the card or its content
 * changes. The card gets an attribute and variables; `styles/theme-picture.css` draws them
 * under the content, so nothing moves and nothing catches a tap.
 */
import {
  bandShare,
  groundShare,
  lightOf,
  picturePlace,
  quietField,
  type Box,
  type Field,
  type Rgb,
} from "$lib/appearance/picturePlace";
import { glassView } from "$lib/appearance/art/glass";
import { builtinGlassName, type CheckoutTone } from "$lib/appearance/art/pictures";
import { screenPoints } from "$lib/appearance/art/screenPoints";
import { themePictureUrl, themeScreenUrl } from "$lib/appearance/art/themeArtView";
import { drawnPicture, type BlockPicture } from "$lib/theme/blockPicture";
import { LOOK_PENDING_ATTRIBUTE } from "$lib/theme/looks";
import {
  colorOf,
  groundOf,
  over,
  scenesOf,
  wordsOf,
  type PictureScene,
  type PictureWord,
} from "./blockPictureCards";

const SHELL = ".theme-light, .theme-dark";
const NAMES = ["", "-place", "-over", "-over-place", "-mask", "-strength"];

/** A file that has come: its shape and where in it something is drawn, in shares. */
type Drawn = {
  image: HTMLImageElement;
  shape: number;
  left: number;
  top: number;
  width: number;
  height: number;
};
/** The files that have come: a second picture of one is instant. */
const drawn = new Map<string, Drawn>();

/** What of a figure's file is the figure: the rest is clear, and is no place taken. */
function edges(image: HTMLImageElement): Omit<Drawn, "image" | "shape"> {
  const SIDE = 96;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = SIDE;
  const context = canvas.getContext("2d", { willReadFrequently: true });
  const whole = { left: 0, top: 0, width: 1, height: 1 };
  if (!context) return whole;
  context.drawImage(image, 0, 0, SIDE, SIDE);
  const { data } = context.getImageData(0, 0, SIDE, SIDE);
  let [left, top, right, bottom] = [SIDE, SIDE, 0, 0];
  for (let index = 3, at = 0; index < data.length; index += 4, at++) {
    if (data[index] < 28) continue;
    const x = at % SIDE;
    const y = Math.floor(at / SIDE);
    left = Math.min(left, x);
    right = Math.max(right, x + 1);
    top = Math.min(top, y);
    bottom = Math.max(bottom, y + 1);
  }
  if (right <= left) return whole;
  return {
    left: left / SIDE,
    top: top / SIDE,
    width: (right - left) / SIDE,
    height: (bottom - top) / SIDE,
  };
}

async function fetched(url: string, figure: boolean): Promise<void> {
  const image = new Image();
  image.src = url;
  await image.decode();
  const shape = image.naturalWidth / image.naturalHeight || 1;
  const parts = figure ? edges(image) : { left: 0, top: 0, width: 1, height: 1 };
  drawn.set(url, { image, shape, ...parts });
}

/** The share of the picture that goes under words besides what their contrast needs. */
const FADE = 0.45;
/** The light a figure throws on its card: how far, in its own sizes, and how strong. */
const LIGHT = { reach: 1.3, share: 0.3 };

type Size = { width: number; height: number };
type Context = CanvasRenderingContext2D;

function sheet({ width, height }: Size): [HTMLCanvasElement, Context | null] {
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(width));
  canvas.height = Math.max(1, Math.round(height));
  return [canvas, canvas.getContext("2d", { willReadFrequently: true })];
}

/** A small picture of a field: every cell a point, which the page draws smoothly. */
function fieldSheet(
  { columns, rows, cell }: Field,
  point: (x: number, y: number, index: number) => readonly [number, number, number, number]
): HTMLCanvasElement {
  const [canvas, context] = sheet({ width: columns, height: rows });
  if (!context) return canvas;
  const data = context.createImageData(columns, rows);
  for (let index = 0; index < columns * rows; index++) {
    const x = ((index % columns) + 0.5) * cell;
    const y = (Math.floor(index / columns) + 0.5) * cell;
    const [r, g, b, a] = point(x, y, index);
    data.data.set([r, g, b, Math.round(a * 255)], index * 4);
  }
  context.putImageData(data, 0, 0);
  return canvas;
}

const addressOf = async (canvas: HTMLCanvasElement) => {
  const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done));
  if (!blob) return "";
  const address = URL.createObjectURL(blob);
  // Ready before the page asks for it: a card never blinks between two of them.
  const image = new Image();
  image.src = address;
  await image.decode().catch(() => undefined);
  return address;
};

/** Everything a picture is drawn from: the same again needs no second drawing. */
type Drawing = Size & {
  scene: PictureScene;
  kind: "figure" | "flat";
  side: "left" | "right";
  place: Box;
  file: Drawn;
  /** 0 to 1. */
  strength: number;
  light: Rgb | null;
  ground: Rgb;
  words: PictureWord[];
};

/** Where the file itself lies for its place: a figure fills it, a band is covered. */
function fileBox({ kind, place, file }: Drawing): Box {
  const wide = place.right - place.left;
  const high = place.bottom - place.top;
  if (kind === "figure") {
    const w = wide / file.width;
    const h = high / file.height;
    const left = place.left - file.left * w;
    const top = place.top - file.top * h;
    return { left, top, right: left + w, bottom: top + h };
  }
  const width = Math.max(wide, high * file.shape);
  const height = width / file.shape;
  const left = place.left + (wide - width) / 2;
  const top = place.top + (high - height) / 2;
  return { left, top, right: left + width, bottom: top + height };
}

/** How strong the figure's light is at a point of the card. */
function lightAt({ place }: Drawing, x: number, y: number): number {
  const rx = (place.right - place.left) * LIGHT.reach;
  const ry = (place.bottom - place.top) * LIGHT.reach;
  const far = Math.hypot(
    (x - (place.left + place.right) / 2) / rx,
    (y - (place.top + place.bottom) / 2) / ry
  );
  return far >= 1 ? 0 : LIGHT.share * (1 - far) ** 2;
}

/** Of a scene without a card the picture ends softly where the block ends. */
function rimAt({ scene, width, height }: Drawing, x: number, y: number): number {
  if (!scene.bare) return 1;
  return Math.min(1, Math.min(x, y, width - x, height - y) / 20);
}

/**
 * The share of the ground each word needs over the picture: by the worst colour under it, as
 * the card would show it with nothing done. A file that may not be read counts as the worst.
 */
function quietWords(drawing: Drawing): (PictureWord & { amount: number })[] {
  const { width, height, ground, words, kind, side, place, strength, light, file } = drawing;
  const [canvas, context] = sheet({ width: width / 2, height: height / 2 });
  if (!context) return words.map((word) => ({ ...word, amount: 1 }));
  const box = fileBox(drawing);
  context.fillStyle = `rgb(${ground.join(" ")})`;
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.globalAlpha = strength;
  context.drawImage(
    file.image,
    box.left / 2,
    box.top / 2,
    (box.right - box.left) / 2,
    (box.bottom - box.top) / 2
  );
  let data: Uint8ClampedArray | null = null;
  try {
    data = context.getImageData(0, 0, canvas.width, canvas.height).data;
  } catch {
    /* A picture of another host. */
  }
  return words.map((word) => {
    const behind = over(word.cover, ground);
    const ink = over(word.ink, behind);
    const bright = lightOf(ink) > lightOf(behind);
    let worst = behind;
    let edge = lightOf(behind);
    const till = {
      x: Math.min(canvas.width, word.right / 2),
      y: Math.min(canvas.height, word.bottom / 2),
    };
    for (let y = Math.max(0, Math.floor(word.top / 2)); y < till.y; y++)
      for (let x = Math.max(0, Math.floor(word.left / 2)); x < till.x; x++) {
        const share = kind === "flat" ? bandShare(x * 2, place, side) : 1;
        if (share <= 0) continue;
        const at = (y * canvas.width + x) * 4;
        const glow = light ? lightAt(drawing, x * 2, y * 2) * strength : 0;
        const drawnThere = [0, 1, 2].map((part) => {
          const own = data ? data[at + part] : bright ? 255 : 0;
          const lit = own + ((light?.[part] ?? 0) - own) * glow;
          return ground[part] + (lit - ground[part]) * share;
        }) as unknown as Rgb;
        const seen = over(word.cover, drawnThere);
        const now = lightOf(seen);
        if (bright ? now > edge : now < edge) [worst, edge] = [seen, now];
      }
    return { ...word, amount: groundShare(ink, worst, behind, word.need) };
  });
}

type Layers = { image: string; place: Box; over: string; mask: string };

/** The files of a drawing: a figure with its light, or a flat picture, its veil and its mask. */
async function layersOf(drawing: Drawing, url: string): Promise<Layers> {
  const { width, height, kind, side, place, file, light, ground } = drawing;
  const words = quietWords(drawing).filter((word) => word.need > 0);
  const share = quietField(width, height, words);
  const fade = quietField(
    width,
    height,
    words.map((word) => ({ ...word, amount: FADE }))
  );
  const kept = (x: number, y: number, at: number) => (1 - fade.values[at]) * rimAt(drawing, x, y);
  const veil = fieldSheet(share, (_x, _y, at) => [...ground, share.values[at]]);
  if (kind === "flat") {
    const mask = fieldSheet(fade, (x, y, at) => [
      0,
      0,
      0,
      bandShare(x, place, side) * kept(x, y, at),
    ]);
    const [over, cut] = await Promise.all([addressOf(veil), addressOf(mask)]);
    return { image: url, place: fileBox(drawing), over, mask: cut };
  }
  // Only what of the figure is in the card, at the points of the screen: shrunk by the page
  // the large file has jagged edges.
  const seenBox = {
    left: Math.max(0, Math.floor(place.left)),
    top: Math.max(0, Math.floor(place.top)),
    right: Math.min(width, Math.ceil(place.right)),
    bottom: Math.min(height, Math.ceil(place.bottom)),
  };
  const points = Math.min(3, devicePixelRatio || 1);
  const [canvas, context] = sheet({
    width: (seenBox.right - seenBox.left) * points,
    height: (seenBox.bottom - seenBox.top) * points,
  });
  if (context) {
    const box = fileBox(drawing);
    context.imageSmoothingQuality = "high";
    context.setTransform(points, 0, 0, points, -seenBox.left * points, -seenBox.top * points);
    context.drawImage(file.image, box.left, box.top, box.right - box.left, box.bottom - box.top);
    const whole = [share.columns * share.cell, share.rows * share.cell] as const;
    context.globalCompositeOperation = "source-atop";
    context.drawImage(veil, 0, 0, ...whole);
    context.globalCompositeOperation = "destination-in";
    context.drawImage(
      fieldSheet(fade, (x, y, at) => [0, 0, 0, kept(x, y, at)]),
      0,
      0,
      ...whole
    );
  }
  const glow = fieldSheet(fade, (x, y, at) => [
    ...(light ?? ground),
    light ? lightAt(drawing, x, y) * kept(x, y, at) * (1 - share.values[at]) : 0,
  ]);
  const [image, over] = await Promise.all([addressOf(canvas), addressOf(glow)]);
  return { image, place: seenBox, over, mask: "" };
}

const px = (value: number) => `${Math.round(value * 10) / 10}px`;
const boxOf = ({ left, top, right, bottom }: Box, x = 0, y = 0) =>
  `${px(left - x)} ${px(top - y)} / ${px(right - left)} ${px(bottom - top)}`;

/** What stands on a cell now: the next picture of the same cell takes it over in one step. */
type Standing = { faces: Set<HTMLElement>; own: string[]; keys: string; leaving: number };
const standing = new WeakMap<HTMLElement, Standing>();

function bare(face: HTMLElement): void {
  face.removeAttribute("data-block-picture");
  face.removeAttribute("data-picture-layer");
  for (const name of NAMES) face.style.removeProperty(`--block-picture${name}`);
}

/** The caption Windows 95 draws in a card stands in its ::before: the picture takes the other. */
function keepsCaption(face: HTMLElement): boolean {
  const [caption, other] = [getComputedStyle(face, "::before"), getComputedStyle(face, "::after")];
  const drawn = caption.content !== "none" && caption.position === "static";
  return drawn && caption.display !== "none" && other.content === "none";
}

/** Attached to a cell: draws the picture on its card while the cell stands. */
export function blockPicture(picture: BlockPicture) {
  const { kind, side, size, strength, source } = drawnPicture(picture);
  return (cell: HTMLElement) => {
    const shell = cell.closest(SHELL);
    const now: Standing = standing.get(cell) ?? { faces: new Set(), own: [], keys: "", leaving: 0 };
    standing.set(cell, now);
    clearTimeout(now.leaving);
    let url = "";
    let gone = false;
    let frame = 0;
    /** The drawing under way: a newer one, or a wipe, makes it late. */
    let turn = 0;
    let tone: CheckoutTone = "dark";

    const put = (faces: Set<HTMLElement>, own: string[], keys: string) => {
      for (const face of now.faces) if (!faces.has(face)) bare(face);
      for (const address of now.own) URL.revokeObjectURL(address);
      Object.assign(now, { faces, own, keys });
    };
    const wipe = () => {
      turn++;
      put(new Set(), [], "");
    };
    /** The file of the figure for its place: the large one where the usual is stretched. */
    const wideEnough = async (file: Drawn, wide: number): Promise<Drawn> => {
      const large = themePictureUrl(source, tone, screenPoints(wide / file.width));
      if (large === url) return file;
      if (!drawn.has(large)) await fetched(large, true).catch(() => undefined);
      return drawn.get(large) ?? file;
    };
    const drawingOf = (scene: PictureScene, file: Drawn): Drawing | null => {
      const { clientWidth: width, clientHeight: height } = scene.frame;
      if (width < 24 || height < 16) return null;
      const words = wordsOf(scene);
      const shape = (file.shape * file.width) / file.height;
      const glass = kind === "figure" ? builtinGlassName(source) : null;
      const light = glass ? colorOf(glassView(glass, { tone }).accent[tone]) : null;
      return {
        scene,
        kind,
        side,
        width,
        height,
        place: picturePlace(width, height, { kind, side, size, shape }, words),
        file,
        strength: strength / 100,
        light: light && [light[0], light[1], light[2]],
        ground: groundOf(scene),
        words,
      };
    };
    const draw = async () => {
      frame = 0;
      // The shell is hidden until its sheets come: its words are not where they will be.
      if (document.documentElement.hasAttribute(LOOK_PENDING_ATTRIBUTE)) return;
      const file = drawn.get(url);
      if (!file) return;
      const drawings = scenesOf(cell).flatMap((scene) => drawingOf(scene, file) ?? []);
      if (!drawings.length) return wipe();
      const faces = new Set(drawings.flatMap(({ scene }) => scene.faces));
      const same = (face: HTMLElement) => now.faces.has(face) && face.dataset.blockPicture === kind;
      const round = (box: Box) =>
        [box.left, box.top, box.right, box.bottom].map((value) => Math.round(value)).join();
      const keys = JSON.stringify([
        url,
        devicePixelRatio,
        drawings.map(({ place, width, height, ground, words, strength: share }) => [
          round(place),
          width,
          height,
          share,
          ground.map(Math.round),
          words.map((word) => [round(word), word.ink, word.cover, word.need]),
        ]),
      ]);
      if (keys === now.keys && [...faces].every(same)) return;
      const mine = ++turn;
      const ready = await Promise.all(
        drawings.map(async (drawing) => {
          const { left, right } = drawing.place;
          const own = kind === "figure" ? await wideEnough(file, right - left) : file;
          return layersOf({ ...drawing, file: own }, url);
        })
      );
      const own = ready.flatMap(({ image, over, mask }) =>
        kind === "figure" ? [image, over] : [over, mask]
      );
      if (gone || mine !== turn) {
        for (const address of own) URL.revokeObjectURL(address);
        return;
      }
      ready.forEach(({ image, place, over, mask }, index) => {
        const { scene, width, height } = drawings[index];
        const from = scene.frame.getBoundingClientRect();
        const whole = {
          left: 0,
          top: 0,
          right: Math.ceil(width / 4) * 4,
          bottom: Math.ceil(height / 4) * 4,
        };
        for (const face of scene.faces) {
          const at = face.getBoundingClientRect();
          const inner = face === scene.frame ? 0 : 1;
          const x = inner * (at.left + face.clientLeft - from.left - scene.frame.clientLeft);
          const y = inner * (at.top + face.clientTop - from.top - scene.frame.clientTop);
          const set = (name: string, value: string) =>
            face.style.setProperty(`--block-picture${name}`, value);
          set("", `url("${image}")`);
          set("-place", boxOf(place, x, y));
          set("-over", `url("${over}")`);
          set("-over-place", boxOf(whole, x, y));
          if (mask) set("-mask", `url("${mask}")`);
          else face.style.removeProperty("--block-picture-mask");
          set("-strength", String(strength / 100));
          if (!face.hasAttribute("data-block-picture") && keepsCaption(face))
            face.setAttribute("data-picture-layer", "after");
          face.setAttribute("data-block-picture", kind);
        }
      });
      put(faces, own, keys);
    };
    const later = () => {
      if (!frame) frame = requestAnimationFrame(() => void draw());
    };
    const load = () => {
      tone = shell?.classList.contains("theme-light") ? "light" : "dark";
      const next = kind === "flat" ? themeScreenUrl(source, tone) : themePictureUrl(source, tone);
      if (next === url) return;
      url = next;
      if (!next) wipe();
      else if (drawn.has(next)) later();
      else
        void fetched(next, kind === "figure").then(() => {
          if (!gone && url === next) later();
        }, wipe);
    };

    const sizes = new ResizeObserver(later);
    // A card that comes after its data is a new element: its size is followed too.
    const follow = () => {
      sizes.disconnect();
      sizes.observe(cell);
      for (const child of cell.querySelectorAll('[data-part], [data-part-base="card"]'))
        sizes.observe(child);
      later();
    };
    const content = new MutationObserver(follow);
    content.observe(cell, { childList: true, characterData: true, subtree: true });
    // The scheme, the colours and the material of the theme are on the shell and the page.
    const looks = new MutationObserver((changes) => {
      if (changes.every((item) => item.target !== shell && item.attributeName === "style")) return;
      load();
      later();
    });
    for (const node of [shell, document.documentElement])
      if (node) looks.observe(node, { attributes: true });
    void document.fonts?.ready.then(() => !gone && later());
    follow();
    load();
    return () => {
      gone = true;
      cancelAnimationFrame(frame);
      for (const observer of [sizes, content, looks]) observer.disconnect();
      // Another picture of this cell comes at once and draws over it; none does, and it goes.
      now.leaving = window.setTimeout(() => put(new Set(), [], ""));
    };
  };
}
