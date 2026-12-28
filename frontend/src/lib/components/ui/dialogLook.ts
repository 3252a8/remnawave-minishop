/**
 * Where the windows of the cabinet open, as the theme says (`dialog_place`):
 * the cabinet's shell gives it to the dialogs drawn inside it. A dialog that names its
 * own variant (the purchase windows follow their template) keeps it, and the admin,
 * mounted apart, never gets one: its windows stay the core's.
 */
import { getContext, hasContext, setContext } from "svelte";

export type DialogPlace = "center" | "sheet" | "page";

/** The theme's look of the windows: the place, and whether the theme styles them at all. */
export type DialogLook = { place: DialogPlace | ""; styled: boolean };

const KEY = Symbol("dialog-look");

/** The shell of the cabinet: the dialogs inside read the theme's look through `read`. */
export function setDialogLook(read: () => DialogLook): void {
  setContext(KEY, read);
}

/** The theme's look for a dialog, or null outside the cabinet's shell. */
export function dialogLookReader(): (() => DialogLook) | null {
  return hasContext(KEY) ? getContext<() => DialogLook>(KEY) : null;
}

/** The look a shell's attributes give (`data-dialog-*`, `looks.ts`). */
export function dialogLookOf(attributes: Record<string, string>): DialogLook {
  const place = attributes["data-dialog-place"];
  return {
    place: place === "sheet" || place === "page" || place === "center" ? place : "",
    styled: Boolean(place || attributes["data-dialog-dim"] || attributes["data-dialog-blur"]),
  };
}
