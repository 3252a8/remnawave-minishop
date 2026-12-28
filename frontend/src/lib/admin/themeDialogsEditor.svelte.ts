/**
 * «Windows and notices» of the theme editor: what it writes in
 * `screens.cabinet.dialogs`, and the samples of a window and of a notice the preview shows.
 */
import { keyValue, setKey } from "$lib/builder/edits";
import type { BuilderDialogs, ThemeBuilder } from "$lib/theme/builder";
import {
  DIALOG_BLUR_DEFAULT,
  DIALOG_BLUR_RANGE,
  DIALOG_DIM_DEFAULT,
  DIALOG_DIM_RANGE,
  THEME_SHELL_SETTINGS,
  type ToastPlace,
} from "$lib/theme/looks";
import { BUILDER_PREVIEW_DIALOG_CLOSED } from "$lib/webapp/builderPreview.svelte";

/** The sample window over the preview («Open a sample window»). */
export const dialogSample = $state({ open: false });

/** The window closed in the preview itself: the button here opens it again. */
export function watchDialogSample(): () => void {
  const listen = (event: MessageEvent) => {
    if (event.origin !== window.location.origin) return;
    if (event.data?.type === BUILDER_PREVIEW_DIALOG_CLOSED) dialogSample.open = false;
  };
  window.addEventListener("message", listen);
  return () => window.removeEventListener("message", listen);
}

/** The sample notice: every new number shows it once more. */
export const toastSample = $state({ count: 0 });

/** The sample window opens on the screen alone: a notice still there would lie over it. */
export function openDialogSample(): void {
  toastSample.count = 0;
  dialogSample.open = true;
}

/** A notice comes over the screen, not over the sample window. */
export function showToastSample(): void {
  dialogSample.open = false;
  toastSample.count += 1;
}

export type DialogChoice = "place" | "toasts";

/** The exact values: the shade in per cent and the blur in pixels, with the core's own. */
export const DIALOG_SCALES = [
  ["dim", DIALOG_DIM_RANGE, DIALOG_DIM_DEFAULT],
  ["blur", DIALOG_BLUR_RANGE, DIALOG_BLUR_DEFAULT],
] as const;
export type DialogScale = (typeof DIALOG_SCALES)[number][0];

const PATH = "screens.cabinet.dialogs";
const SETTING = {
  place: "dialog_place",
  toasts: "toast_place",
} as const;

function baseOf(field: DialogChoice, baseLooks: Record<string, string>): string {
  const setting = SETTING[field];
  return baseLooks[setting] ?? THEME_SHELL_SETTINGS[setting].default;
}

/** A choice: the draft's, the base's, or the core's. */
export function dialogsChoice(
  builder: ThemeBuilder,
  field: DialogChoice,
  baseLooks: Record<string, string>
): string {
  const own = (keyValue(builder, PATH) as BuilderDialogs | undefined)?.[field];
  return own ?? baseOf(field, baseLooks);
}

/** A choice set; the base's own value is written as none. */
export function withDialogsChoice(
  builder: ThemeBuilder,
  field: DialogChoice,
  value: string,
  baseLooks: Record<string, string>
): ThemeBuilder {
  return setKey(
    builder,
    `${PATH}.${field}`,
    value === baseOf(field, baseLooks) ? undefined : value
  );
}

/** A place of the notices: the edge, then the side. */
export const TOAST_EDGES = ["top", "bottom"] as const;
export const TOAST_SIDES = ["left", "center", "right"] as const;
export type ToastEdge = (typeof TOAST_EDGES)[number];
export type ToastSide = (typeof TOAST_SIDES)[number];

export function toastParts(
  builder: ThemeBuilder,
  baseLooks: Record<string, string>
): { edge: ToastEdge; side: ToastSide } {
  const [edge, side] = dialogsChoice(builder, "toasts", baseLooks).split("-");
  return { edge: edge as ToastEdge, side: side as ToastSide };
}

/**
 * The place set. The core's own is written too: chosen, it stands clear of the menu of a
 * phone, where the core without a theme's word lets a notice lie over it.
 */
export function withToastPlace(
  builder: ThemeBuilder,
  edge: ToastEdge,
  side: ToastSide
): ThemeBuilder {
  const place: ToastPlace = `${edge}-${side}`;
  return setKey(builder, `${PATH}.toasts`, place);
}

const scaleOf = (name: DialogScale) => DIALOG_SCALES.find(([field]) => field === name)!;

/** An exact value: the draft's, or the core's (no base sets one). */
export function dialogsScale(builder: ThemeBuilder, field: DialogScale): number {
  return (keyValue(builder, PATH) as BuilderDialogs | undefined)?.[field] ?? scaleOf(field)[2];
}

/** An exact value set; the core's own is written as none. */
export function withDialogsScale(
  builder: ThemeBuilder,
  field: DialogScale,
  value: number
): ThemeBuilder {
  return setKey(builder, `${PATH}.${field}`, value === scaleOf(field)[2] ? undefined : value);
}

/**
 * The stops of a slider: the ends, the chosen value and the core's own named — the
 * core's with its mark, so the owner sees where the core stands.
 */
export function dialogsStops(
  field: DialogScale,
  chosen: number,
  coreLabel: (value: string) => string
): { value: string; label: string }[] {
  const [, [from, to, step], core] = scaleOf(field);
  const unit = field === "dim" ? " %" : " px";
  const out: { value: string; label: string }[] = [];
  for (let value = from; value <= to; value += step) {
    const text = `${value}${unit}`;
    out.push({
      value: String(value),
      label:
        value === core
          ? coreLabel(text)
          : value === from || value === to || value === chosen
            ? text
            : "",
    });
  }
  return out;
}
