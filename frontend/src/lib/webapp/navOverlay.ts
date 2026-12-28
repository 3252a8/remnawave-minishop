/**
 * An open menu over the screen (the sheet, the round button's fan): the rest of
 * the shell is `inert` while it is open, Escape closes it, and the focus goes into
 * it and back to the button that opened it. In the theme editor's preview the focus
 * stays in the editor.
 */
import { previewing } from "./builderPreview.svelte";

const STEP = "menuOpen";

/**
 * The browser's «Back» closes the open menu instead of leaving the screen: the menu takes a
 * step of its own in the history. The returned function gives the step back when the menu is
 * closed in another way, and calls `then` once the history is as it was.
 */
export function backCloses(close: () => void): (then?: () => void) => void {
  // The preview shares its history with the admin: «Back» there leaves the editor.
  if (previewing.on) return (then) => then?.();
  let held = true;
  let after: (() => void) | undefined;
  window.history.pushState({ ...window.history.state, [STEP]: true }, "");
  const onPop = (event: PopStateEvent) => {
    window.removeEventListener("popstate", onPop, true);
    // A page opened by the code of a plugin says so with an event of its own: it goes on.
    if (event.isTrusted) event.stopImmediatePropagation();
    if (held) {
      held = false;
      close();
    }
    after?.();
  };
  window.addEventListener("popstate", onPop, true);
  return (then) => {
    if (!held) return then?.();
    held = false;
    if (window.history.state?.[STEP]) {
      after = then;
      window.history.back();
      return;
    }
    // Another screen has been opened over the menu: the step stays under it.
    window.removeEventListener("popstate", onPop, true);
    then?.();
  };
}

/** Makes everything but `keep` inert under `root`; returns what undoes it. */
export function inertSiblings(root: Element | null, keep: Element): () => void {
  if (!root) return () => {};
  const changed: HTMLElement[] = [];
  for (const child of Array.from(root.children)) {
    if (child === keep || child.contains(keep) || !(child instanceof HTMLElement)) continue;
    if (child.inert) continue;
    child.inert = true;
    changed.push(child);
  }
  return () => {
    for (const child of changed) child.inert = false;
  };
}

/**
 * While the overlay `element` is open: the shell around it is inert, the first
 * current or first item takes the focus, Escape calls `close`. The returned
 * function restores the page and gives the focus back to `opener`.
 */
export function openOverlay(
  element: HTMLElement,
  { shell, opener, close }: { shell: Element | null; opener: HTMLElement | null; close: () => void }
): () => void {
  const restore = inertSiblings(shell, element);
  const onKey = (event: KeyboardEvent) => {
    if (event.key !== "Escape") return;
    event.preventDefault();
    event.stopPropagation();
    close();
  };
  document.addEventListener("keydown", onKey, true);
  const first =
    element.querySelector<HTMLElement>('[aria-current="page"]') ||
    element.querySelector<HTMLElement>("button, a[href]");
  if (!previewing.on) first?.focus({ preventScroll: true });
  return () => {
    document.removeEventListener("keydown", onKey, true);
    restore();
    if (!previewing.on) opener?.focus({ preventScroll: true });
  };
}
