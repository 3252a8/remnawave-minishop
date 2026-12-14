/**
 * The picture behind a window takes the place the words leave it. When a choice gives
 * it another one, what is drawn goes there from where it was seen and from the size it
 * had. Only transform and opacity change on the way, so nothing is drawn again.
 */
import { glideTiming } from "$lib/components/dialogGlide.js";

/** A part of the picture: the line it stands on and its sizes. */
type Place = { y: number; width: number; height: number };
type Part = Place & {
  node: HTMLElement;
  origin: string;
  /** The figures at the sides are smaller, and so is every step they make. */
  scale: number;
};

/** What a transform does to a node at this moment. */
function transformOf(node: Element | null): DOMMatrix {
  const value = node ? getComputedStyle(node).transform : "none";
  return new DOMMatrix(value === "none" ? "" : value);
}

function partsOf(card: HTMLElement): Part[] {
  const stage = card.querySelector<HTMLElement>(".co-stage-set");
  if (!stage) {
    const layer = card.querySelector<HTMLElement>(".co-scene-art");
    const art = layer?.querySelector<HTMLElement>(".co-scene-page .co-art");
    if (!layer || !art?.offsetWidth) return [];
    const y = art.offsetTop;
    const size = art.offsetWidth;
    return [{ node: layer, y, width: size, height: size, origin: `50% ${y}px`, scale: 1 }];
  }
  const parts: Part[] = [];
  // An object and the words in it are placed by their middle.
  for (const node of stage.querySelectorAll<HTMLElement>(".co-object, .co-object-gain")) {
    const { offsetTop: y, offsetWidth: width, offsetHeight: height } = node;
    const page = node.closest(".co-scene-page");
    if (width)
      parts.push({ node, y, width, height, origin: "50% 50%", scale: transformOf(page).a || 1 });
  }
  const lines = stage.querySelector<HTMLElement>(".co-stage-lines");
  if (lines) {
    const { offsetWidth: width, offsetHeight: height } = lines;
    const y = lines.offsetTop + height / 2;
    parts.push({ node: lines, y, width, height, origin: "50% 50%", scale: 1 });
  }
  // The light is drawn around the object in front and grows with it.
  const light = stage.querySelector<HTMLElement>(".co-stage-light");
  const front = parts.find(({ node }) => node.matches(".is-front > *")) || parts[0];
  if (light && front) parts.push({ ...front, node: light, origin: `50% ${front.y}px`, scale: 1 });
  return parts;
}

const layerOf = (card: HTMLElement) =>
  card.querySelector<HTMLElement>(".co-stage-set, .co-scene-art");

export function createPictureGlide(card: HTMLElement, motion: () => string) {
  const places = new Map<HTMLElement, Place>();
  /** The same as they are drawn at this moment, maybe on their way. */
  const drawn = new Map<HTMLElement, Place>();
  const running = new Map<HTMLElement, Animation>();
  let strength = "";
  let shownStrength = 1;
  let fade: Animation | null = null;

  const strengthOf = () =>
    card.parentElement?.style.getPropertyValue("--co-picture-strength") || "";

  return {
    /** Before the place changes. */
    remember(): void {
      places.clear();
      drawn.clear();
      for (const { node, y, width, height, scale } of partsOf(card)) {
        places.set(node, { y, width, height });
        const { a, d, f } = running.has(node) ? transformOf(node) : new DOMMatrix();
        drawn.set(node, { y: y + f * scale, width: width * a, height: height * d });
      }
      const layer = layerOf(card);
      strength = strengthOf();
      shownStrength = layer ? Number(getComputedStyle(layer).opacity) : 1;
    },
    /** It has changed, or stays as it was. */
    go(): void {
      const timing = glideTiming(motion());
      const layer = layerOf(card);
      if (!timing || !layer || typeof layer.animate !== "function") return;
      for (const { node, y, width, height, origin, scale } of partsOf(card)) {
        const place = places.get(node);
        const from = drawn.get(node);
        if (!place || !from) continue;
        if (place.y === y && place.width === width && place.height === height) continue;
        running.get(node)?.cancel();
        const transform = `translateY(${(from.y - y) / scale}px) scale(${from.width / width}, ${from.height / height})`;
        const animation = node.animate(
          [
            { transformOrigin: origin, transform },
            { transformOrigin: origin, transform: "none" },
          ],
          timing
        );
        running.set(node, animation);
        animation.onfinish = () => running.delete(node);
      }
      if (strength === strengthOf()) return;
      fade?.cancel();
      fade = layer.animate([{ opacity: shownStrength }, {}], timing);
    },
    stop(): void {
      for (const animation of running.values()) animation.cancel();
      fade?.cancel();
    },
  };
}
