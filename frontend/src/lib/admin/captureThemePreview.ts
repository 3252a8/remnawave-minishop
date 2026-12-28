import { toBlob } from "html-to-image";

const PREVIEW_WIDTH = 1280;
const PREVIEW_HEIGHT = 800;
const PREVIEW_TIMEOUT = 15_000;
/** The page has come to rest when nothing moved for this long; past the limit it is taken as it is. */
const STILL_FOR = 400;
const STILL_LIMIT = 6_000;

function wait(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

async function waitForStylesheets(doc: Document): Promise<void> {
  const links = Array.from(doc.querySelectorAll<HTMLLinkElement>('link[rel="stylesheet"]'));
  await Promise.all(
    links.map(
      (link) =>
        new Promise<void>((resolve, reject) => {
          if (link.sheet) {
            resolve();
            return;
          }
          link.addEventListener("load", () => resolve(), { once: true });
          link.addEventListener("error", () => reject(new Error("preview_stylesheet_failed")), {
            once: true,
          });
        })
    )
  );
}

async function waitForAnimationFrames(doc: Document): Promise<void> {
  const requestFrame = doc.defaultView?.requestAnimationFrame;
  if (!requestFrame) {
    await wait(32);
    return;
  }
  await new Promise<void>((resolve) => requestFrame(() => requestFrame(() => resolve())));
}

async function waitForImages(doc: Document): Promise<void> {
  await Promise.all(
    Array.from(doc.images).map(async (image) => {
      if (!image.complete) {
        await new Promise<void>((resolve, reject) => {
          image.addEventListener("load", () => resolve(), { once: true });
          image.addEventListener("error", () => reject(new Error("preview_image_failed")), {
            once: true,
          });
        });
      }
      if (typeof image.decode === "function") await image.decode();
    })
  );
}

/** The blocks of the screen and what still comes in; a motion that repeats (a theme's own, a dot that
 * asks for attention) is no obstacle. */
function outlineOf(doc: Document): string {
  const coming = doc
    .getAnimations()
    .filter(
      (animation) =>
        animation.playState === "running" && animation.effect?.getComputedTiming().iterations === 1
    ).length;
  const places = Array.from(
    doc.querySelectorAll(".app-shell main, .app-shell [data-part]"),
    (part) => {
      const { top, left, width, height } = part.getBoundingClientRect();
      return [top, left, width, height].map(Math.round).join(" ");
    }
  );
  return coming ? "" : places.join("|");
}

/** Blocks come in one after another and by an animation: half of one is no picture of a theme. */
async function waitForStillness(doc: Document): Promise<void> {
  const deadline = Date.now() + STILL_LIMIT;
  let seen = "";
  let since = Date.now();
  while (Date.now() < deadline) {
    const now = outlineOf(doc);
    if (!now || now !== seen) {
      seen = now;
      since = Date.now();
    } else if (Date.now() - since >= STILL_FOR) return;
    await wait(50);
  }
}

/**
 * The home screen as a customer sees it: the shell alone stands there while the shop is
 * still loading, and a screen or a block that waits for its data draws a placeholder.
 */
const HOME = '.app-shell[data-screen="home"] main';
const WAITING = '.app-shell :is(.loader, .screen-loading-pending, [aria-busy="true"])';

export async function waitForPreviewReady(doc: Document): Promise<void> {
  const deadline = Date.now() + PREVIEW_TIMEOUT;
  while (doc.readyState !== "complete" || !doc.querySelector(HOME) || doc.querySelector(WAITING)) {
    if (Date.now() >= deadline) throw new Error("preview_load_failed");
    await wait(50);
  }
  await waitForStylesheets(doc);
  await waitForImages(doc);
  await doc.fonts.ready;
  await waitForAnimationFrames(doc);
  await waitForStillness(doc);
}

/** The theme's page colour, for the picture has no page under it. */
function pageColor(doc: Document, shell: HTMLElement): string {
  const seen = [shell, doc.body, doc.documentElement]
    .map((element) => doc.defaultView?.getComputedStyle(element).backgroundColor ?? "")
    .find((color) => color && color !== "transparent" && color !== "rgba(0, 0, 0, 0)");
  return seen || "#000000";
}

export async function captureThemePreview(url: string): Promise<Blob> {
  const iframe = document.createElement("iframe");
  iframe.src = url;
  iframe.width = String(PREVIEW_WIDTH);
  iframe.height = String(PREVIEW_HEIGHT);
  iframe.setAttribute("aria-hidden", "true");
  Object.assign(iframe.style, {
    position: "fixed",
    left: "-10000px",
    top: "0",
    width: `${PREVIEW_WIDTH}px`,
    height: `${PREVIEW_HEIGHT}px`,
    border: "0",
    opacity: "0.01",
    pointerEvents: "none",
  });
  document.body.appendChild(iframe);
  try {
    await new Promise<void>((resolve, reject) => {
      const timeout = window.setTimeout(
        () => reject(new Error("preview_load_failed")),
        PREVIEW_TIMEOUT
      );
      iframe.addEventListener(
        "load",
        () => {
          window.clearTimeout(timeout);
          resolve();
        },
        { once: true }
      );
      iframe.addEventListener(
        "error",
        () => {
          window.clearTimeout(timeout);
          reject(new Error("preview_load_failed"));
        },
        { once: true }
      );
    });
    const previewDocument = iframe.contentDocument;
    if (!previewDocument) throw new Error("preview_load_failed");
    await waitForPreviewReady(previewDocument);
    const shell = previewDocument.querySelector<HTMLElement>(".app-shell");
    if (!shell) throw new Error("preview_load_failed");
    const blob = await toBlob(shell, {
      width: PREVIEW_WIDTH,
      height: PREVIEW_HEIGHT,
      canvasWidth: PREVIEW_WIDTH,
      canvasHeight: PREVIEW_HEIGHT,
      pixelRatio: 1,
      // The page behind the shell: a light theme or a glass one lets it through.
      backgroundColor: pageColor(previewDocument, shell),
    });
    if (!blob) throw new Error("preview_capture_failed");
    return blob;
  } finally {
    iframe.remove();
  }
}
