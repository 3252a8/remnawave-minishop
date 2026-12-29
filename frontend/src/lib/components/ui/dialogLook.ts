/**
 * Where the windows of the cabinet open, as the theme says (`dialog_place`):
 * the cabinet's shell gives it to the dialogs drawn inside it. A dialog that names its
 * own variant (the purchase windows follow their template) keeps it, and the admin,
 * mounted apart, never gets one: its windows stay the core's.
 */
import { createContext } from "svelte";

export type DialogPlace = "center" | "sheet" | "page";

/** The theme's look of the windows: the place, and whether the theme styles them at all. */
export type DialogLook = { place: DialogPlace | ""; styled: boolean };

const [read, setDialogLook, has] = createContext<() => DialogLook>();
export { setDialogLook };

/** The theme's look for a dialog, or null outside the cabinet's shell. */
export function dialogLookReader(): (() => DialogLook) | null {
  return has() ? read() : null;
}

/** The look a shell's attributes give (`data-dialog-*`, `looks.ts`). */
export function dialogLookOf(attributes: Record<string, string>): DialogLook {
  const place = attributes["data-dialog-place"];
  return {
    place: place === "sheet" || place === "page" || place === "center" ? place : "",
    styled: Boolean(place || attributes["data-dialog-dim"] || attributes["data-dialog-blur"]),
  };
}
