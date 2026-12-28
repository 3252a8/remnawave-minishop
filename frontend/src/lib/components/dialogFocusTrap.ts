import { tick } from "svelte";
import { isDrawn } from "$lib/visible";

const FOCUSABLE_SELECTOR =
  "button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex='-1'])";

/**
 * The controls Tab stops at. A radio group keeps one of its buttons in the tab
 * order and the rest at -1: landing on one of those would let an arrow key change
 * the choice. Where nothing else is left, any control is better than none.
 */
export function dialogControls(dialog: ParentNode | null | undefined): HTMLElement[] {
  const all = Array.from(dialog?.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR) || []);
  const stops = all.filter((node) => node.tabIndex >= 0);
  return stops.length ? stops : all;
}

export function focusFirstDialogControl(getDialog: () => HTMLElement | null): void {
  if (typeof window === "undefined") return;
  // Bindings and portalled content must be ready before the next keyboard event.
  void tick().then(() => {
    dialogControls(getDialog())[0]?.focus();
  });
}

export function restoreFocusOnDialogClose(dialog: HTMLElement): () => void {
  const trigger = document.activeElement;
  const parentCard = trigger?.closest<HTMLElement>(".dialog-card");
  return () => {
    const active = document.activeElement;
    if (active !== document.body && active?.closest('[role="dialog"]') !== dialog) return;

    if (trigger instanceof HTMLElement && trigger.isConnected && !trigger.matches(":disabled")) {
      trigger.focus({ preventScroll: true });
    } else if (parentCard?.isConnected) {
      dialogControls(parentCard)[0]?.focus({ preventScroll: true });
    }
  };
}

export function handleDialogFocusTrap(
  event: KeyboardEvent,
  dialog: HTMLElement | null,
  onEscape: () => void
): void {
  if (!dialog || event.defaultPrevented) return;
  if (event.key === "Escape") {
    // Portalled menus handle Escape after it bubbles past the dialog trigger.
    if (dialog.querySelector('[aria-haspopup][aria-expanded="true"]')) return;
    event.preventDefault();
    onEscape();
    return;
  }
  if (event.key !== "Tab") return;
  // A part of the dialog may be hidden for a while: focus cannot go there.
  const focusable = dialogControls(dialog).filter((node) =>
    isDrawn(node, { visibilityProperty: true })
  );
  if (!focusable.length) return;
  const first = focusable[0];
  const last = focusable.at(-1) || first;
  const outside = !dialog.contains(document.activeElement);
  if (event.shiftKey && (document.activeElement === first || outside)) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && (document.activeElement === last || outside)) {
    event.preventDefault();
    first.focus();
  }
}
