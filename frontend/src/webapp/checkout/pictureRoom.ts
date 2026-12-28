/**
 * Where the words of a pictured window start. The picture is drawn under the
 * whole window and the words are laid out by the blocks, so the window tells the
 * picture how much of it is free. The picture yields: in a low window it keeps
 * what the choices leave. When the words scroll over it, it fades.
 */

import { GLIDING } from "$lib/components/dialogGlide.js";
import { CHECKOUT_PICTURE_SIZE } from "$lib/appearance/art/pictures.js";
import { layoutTop } from "./blockGlide.js";
import { createPictureGlide } from "./pictureGlide.js";

/** The share of the picture's place taken to show the last rows as well. */
const MOST_CUT = 0.27;
/** What always stays over the words: a strip of colour. */
const LEAST_ROOM = 12;
/**
 * Over anything else the picture ends by itself and has to be seen: a share of the window.
 * So it is where the choices do not fit anyhow: a picture gone for nothing is no picture.
 */
const LEAST_SEEN = 0.16;
/** A picture goes on behind the words: its box is this much taller than the place above them. */
const REACH = 1.462;
/** A lower place shows nothing of a picture: from the first number to the second it goes out. */
const SHOWN = { behind: [LEAST_ROOM, 44], apart: [40, 84] };
/** Over the words the picture melts into the ground; this much room takes the widest melting. */
const MELT = 76;
/** The shapes of every picture end here, as a share of its height: the words come after. */
const SHAPES_END = 0.6;
/** And here in the place they have, which a picture that goes on behind words may overstep. */
const FITS = { behind: 0.94, apart: 0.8 };
const { width: WIDTH, height: HEIGHT } = CHECKOUT_PICTURE_SIZE;
/** An object on a stage needs this much to be told: from the first number to the second it comes. */
const OBJECT_SHOWN = [28, 56];
/** With less than this over the names of both neighbours, the object stands between them. */
const OVER_NAMES = 84;
/** What the object keeps off: the words of the header, its cross and the bar of steps. */
const HEAD_PARTS = [
  ".co-title-line",
  ".co-title:not(:has(.co-title-line))",
  ".co-subtitle",
  ".co-header-number",
  ".co-progress",
  ".co-close svg",
  ".co-back svg",
  ".dialog-close-button svg",
]
  .map((part) => `.dialog-head ${part}`)
  .join(", ");
/** How far the words scroll until the picture has faded. */
const FADE = 140;
/** What is hidden below the edge is told by a fade that grows to its full size this soon. */
const MORE = 24;

/**
 * These may wait below the edge of a low window. Everything else says what is
 * bought, for how long and how it is paid, or costs money: it is seen at once.
 */
const MAY_WAIT = ["promo", "balance", "description", "text", "divider", "summary"]
  .map((type) => `[data-block="${type}"]`)
  .join(", ");

export type PictureRoomNeeds = {
  /** The height of the picture's place when nothing presses. */
  room: number;
  /** The least that stays of it. */
  least: number;
  /** Pixels that do not fit: everything, and the rows that must be seen. */
  missing: number;
  missingChoices: number;
};

/** How much lower the picture's place gets. */
export function pictureRoomCut({ room, least, missing, missingChoices }: PictureRoomNeeds): number {
  const polite = Math.min(missing, room * MOST_CUT);
  const needed = Math.min(missingChoices, room - least);
  return Math.round(Math.max(0, polite, needed));
}

const PROPERTIES = [
  "--co-scene-top",
  "--co-picture-from",
  "--co-picture-end",
  "--co-picture-cut",
  "--co-picture-lift",
  "--co-picture-strength",
  "--co-melt",
  "--co-veil",
  "--co-below",
  "--co-room-cut",
  "--co-stage-top",
  "--co-stage-end",
  "--co-sides",
];

export const measurePictureRoom =
  (motion: () => string) =>
  (body: HTMLElement): (() => void) | undefined =>
    follow(body, motion);

function follow(body: HTMLElement, motion: () => string): (() => void) | undefined {
  const card = body.closest<HTMLElement>(".dialog-card");
  const scroller = body.closest<HTMLElement>(".scroll-area__viewport");
  if (!card || !scroller || typeof ResizeObserver === "undefined") return;
  // Not on the card: its own style is written anew with every other tariff.
  const host = card.parentElement || card;
  // Every write makes the browser style the whole window anew, so only changes are
  // written, and writes do not alternate with measuring.
  const written = new Map<string, string>();
  const set = (name: string, value: string) => {
    if (written.get(name) === value) return;
    written.set(name, value);
    host.style.setProperty(name, value);
  };

  // A preview is drawn scaled down: what is measured on the screen is brought back to
  // the pixels of the window, or the place of the picture would be scaled twice.
  let scale = 1;
  function boxOf(node: Element): { top: number; bottom: number } {
    const { top, bottom } = node.getBoundingClientRect();
    return { top: top / scale, bottom: bottom / scale };
  }

  let room: HTMLElement | null = null;
  let height = 0;
  // Once the customer does something here, the words keep their place: what
  // opens later only makes the window longer.
  let touched = false;
  const touch = () => (touched = true);

  /** The lower edge of the last row that must be seen, from the top of the content. */
  function choicesEnd(): number {
    const top = layoutTop(scroller!, card!);
    const ends = [...body.querySelectorAll<HTMLElement>(".checkout-block, .co-lead-piece")]
      .filter((block) => !block.matches(MAY_WAIT) && block.offsetHeight > 0)
      .map((block) => layoutTop(block, card!) + block.offsetHeight - top);
    return Math.max(0, ...ends);
  }

  // What the last cut was made for: an observer also tells of our own changes.
  let settled = "";
  const sizes = (place: HTMLElement) =>
    [scroller!.clientHeight, scroller!.scrollHeight, body.offsetHeight, place.offsetHeight].join();

  function cut(place: HTMLElement): void {
    if (touched && scroller!.clientHeight === height) return;
    if (settled === sizes(place)) return;
    set("--co-room-cut", "0px");
    height = scroller!.clientHeight;
    // The store's description is read last: it may wait below the edge.
    const last = body.querySelector<HTMLElement>('[data-block="description"]:last-child');
    const missing = scroller!.scrollHeight - height;
    const below = missing > 0 ? MORE : 0;
    const missingChoices = choicesEnd() + below - height;
    const full = place.offsetHeight;
    const seen = apart(place) || missingChoices > full - LEAST_ROOM;
    set(
      "--co-room-cut",
      `${pictureRoomCut({
        room: full,
        least: seen ? Math.round(height * LEAST_SEEN) : LEAST_ROOM,
        missing: missing - (last ? last.offsetHeight + 14 - MORE : 0),
        missingChoices,
      })}px`
    );
    // A window as high as its content gets lower with the picture.
    height = scroller!.clientHeight;
    settled = sizes(place);
  }

  const apart = (place: HTMLElement) => place.classList.contains("is-apart");
  const glide = createPictureGlide(card, motion);
  const observer = new ResizeObserver(measure);
  function measure(): void {
    // A window on its way to another height has the sizes of no place at all.
    if (card!.hasAttribute(GLIDING)) return;
    if (touched) glide.remember();
    arrange();
    if (touched) glide.go();
  }
  const arrived = new MutationObserver(measure);

  function arrange(): void {
    const place = body.querySelector<HTMLElement>(".co-picture-room");
    if (place !== room) {
      if (room) observer.unobserve(room);
      if (place) observer.observe(place);
      room = place;
    }
    if (!place) return scrolled();
    const drawn = card!.getBoundingClientRect().width / card!.offsetWidth;
    scale = Math.abs(drawn - 1) > 0.01 ? drawn || 1 : 1;
    cut(place);
    const edge = boxOf(card!).top;
    const header = card!.querySelector(".dialog-head");
    const head = header ? boxOf(header).bottom : edge;
    // Under a header in large print the picture starts below it, not behind.
    const start = card!.dataset.scene === "below" ? Math.round(head - edge) : 0;
    const top = edge - scroller!.scrollTop + start;
    const end = Math.round(boxOf(place).bottom - top);
    // What stands over the choices (an unfinished payment) takes the picture's first place.
    const stepBox = place.closest(".co-step");
    const step = stepBox ? boxOf(stepBox).top : undefined;
    const from = step === undefined ? 0 : step - boxOf(body).top;
    // A picture covers its place from side to side: on a low window a part of it
    // does not fit. It moves up so that its shapes still end over the words.
    const art = card!.querySelector<HTMLElement>(".co-scene-art");
    const tall = ((art?.clientWidth || 0) * HEIGHT) / WIDTH;
    const high = place.offsetHeight;
    const below = scroller!.scrollHeight - scroller!.clientHeight - scroller!.scrollTop;
    const over = scroller!.scrollTop;
    const fits = apart(place) ? FITS.apart : FITS.behind;
    set("--co-scene-top", `${start}px`);
    set("--co-picture-from", `${Math.round(Math.max(0, from))}px`);
    set("--co-picture-end", `${end}px`);
    set("--co-picture-cut", `${Math.round(Math.max(0, tall - end * REACH))}px`);
    set("--co-picture-lift", `${Math.round(Math.max(0, tall * SHAPES_END - end * fits))}px`);
    const stage = card!.querySelector<HTMLElement>(".co-stage");
    const object = stage && stageRoom(stage, place, from > 0 ? step! : -Infinity);
    const [none, whole] = object ? OBJECT_SHOWN : apart(place) ? SHOWN.apart : SHOWN.behind;
    const left = ((object || high) - none) / (whole - none);
    set("--co-picture-strength", Math.max(0, Math.min(1, left)).toFixed(2));
    set("--co-melt", Math.max(0.3, Math.min(1, high / MELT)).toFixed(2));
    veil(below, over);
  }
  /**
   * The free place between the header and the words, where an object stands in the
   * middle. Returns its height.
   */
  function stageRoom(stage: HTMLElement, place: HTMLElement, after: number): number {
    const zero = boxOf(stage).top;
    const heads = [...card!.querySelectorAll(HEAD_PARTS)].map((part) => boxOf(part).bottom);
    const first = Math.max(zero, ...heads, after);
    const scrolledBy = scroller!.scrollTop + (place.closest(".co-choices")?.scrollTop || 0);
    let end = boxOf(place).bottom + scrolledBy;
    // In a low window the object goes down between the two names beside it, and no
    // figures look out behind them.
    const names = card!.querySelector<HTMLElement>(".co-beside");
    const low = Boolean(names) && end - first < OVER_NAMES;
    if (names && low) end = boxOf(card!).top + layoutTop(names, card!) + names.offsetHeight;
    set("--co-sides", low ? "0" : "1");
    set("--co-stage-top", `${Math.ceil(first - zero)}px`);
    set("--co-stage-end", `${Math.round(end - zero)}px`);
    return Math.max(1, end - first);
  }
  function scrolled(): void {
    if (card!.hasAttribute(GLIDING)) return;
    const below = scroller!.scrollHeight - scroller!.clientHeight - scroller!.scrollTop;
    veil(below, scroller!.scrollTop);
  }
  function veil(below: number, over: number): void {
    set("--co-veil", Math.min(1, over / FADE).toFixed(2));
    set("--co-below", Math.max(0, Math.min(1, below / MORE)).toFixed(2));
  }

  measure();
  observer.observe(scroller);
  observer.observe(body);
  arrived.observe(card, { attributeFilter: [GLIDING] });
  scroller.addEventListener("scroll", scrolled, { passive: true });
  card.addEventListener("pointerdown", touch, { capture: true, passive: true });
  card.addEventListener("keydown", touch, { capture: true });
  return () => {
    observer.disconnect();
    arrived.disconnect();
    glide.stop();
    scroller.removeEventListener("scroll", scrolled);
    card.removeEventListener("pointerdown", touch, { capture: true });
    card.removeEventListener("keydown", touch, { capture: true });
    for (const name of PROPERTIES) host.style.removeProperty(name);
  };
}
