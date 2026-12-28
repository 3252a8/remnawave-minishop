/**
 * The status of the places of «Devices» as a theme words it
 * (`layout.devices.params.summary.status`): the text, the icon and the colour of a state.
 * Without the theme's own they are the core's: its whole sentence where there is room for
 * one, a few words on a badge or beside a dot.
 */
import type {
  BuilderDevicesStatus,
  StatusColor,
  StatusForm,
  StatusPlace,
  StatusState,
} from "$lib/theme/devicesParams";
import type { Translate } from "./types.js";

export type Places = { used: number; limit: number | null };

/** Forms short enough to stand beside the heading. */
export const HEADING_FORMS: readonly StatusForm[] = ["badge", "dot"];
const SHORT_FORMS = HEADING_FORMS;

export const STATUS_ICONS: Record<StatusState, string> = {
  available: "CheckCircle2",
  reached: "TriangleAlert",
  unlimited: "BadgeCheck",
};
export const STATUS_STATE_COLORS: Record<StatusState, StatusColor> = {
  available: "success",
  reached: "warning",
  unlimited: "accent",
};

const COLOR_VARIABLES: Record<StatusColor, string> = {
  accent: "var(--accent-readable, var(--accent))",
  success: "var(--success-text)",
  warning: "var(--warning-text)",
  danger: "var(--danger-text)",
  muted: "var(--muted)",
};

/** The key of the core's own text of a state in a form. */
export function statusTextKey(form: StatusForm, state: StatusState): string {
  return SHORT_FORMS.includes(form) ? `wa_devices_status_${state}` : `wa_devices_progress_${state}`;
}

/** The numbers in a theme's text; nothing else of it is a pattern. */
export function filledStatusText(text: string, { used, limit }: Places): string {
  const values: Record<string, string> = {
    used: String(used),
    limit: limit === null ? "∞" : String(limit),
    free: limit === null ? "∞" : String(Math.max(0, limit - used)),
  };
  return text.replace(/\{(free|used|limit)\}/g, (_match, name: string) => values[name]);
}

export type ShownStatus = {
  form: StatusForm;
  place: StatusPlace;
  text: string;
  /** The name of the icon; "" where the form has none. */
  icon: string;
  /** A CSS colour; "" for the core's own of the plain text. */
  color: string;
  /** The colour of the ground and of the dot: brighter than the one words are read in. */
  ground: string;
  /** The text is the core's whole sentence: it says what to do at the limit. */
  sentence: boolean;
};

export function shownStatus(
  status: BuilderDevicesStatus | undefined,
  state: StatusState,
  places: Places,
  t: Translate,
  /** The core's sentence, where the screen has a better one than the state's own. */
  sentence = "",
  /** What the view says itself in a few words, whatever the form. */
  words = ""
): ShownStatus {
  const form = status?.form ?? "text";
  const own = status?.states?.[state] ?? {};
  const plain = form === "text";
  const color = own.color ?? (plain ? "" : STATUS_STATE_COLORS[state]);
  return {
    form,
    place: HEADING_FORMS.includes(form) ? (status?.place ?? "below") : "below",
    text: own.text
      ? filledStatusText(own.text, places)
      : words || (!SHORT_FORMS.includes(form) && sentence) || t(statusTextKey(form, state)),
    icon: form === "dot" || form === "none" ? "" : own.icon || (plain ? "" : STATUS_ICONS[state]),
    color: color ? (COLOR_VARIABLES[color as StatusColor] ?? color) : "",
    ground: color ? (color in COLOR_VARIABLES ? `var(--${color})` : color) : "",
    sentence: !own.text && !words && (plain || form === "strip"),
  };
}
