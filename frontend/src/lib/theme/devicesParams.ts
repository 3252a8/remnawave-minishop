/**
 * The parameters of the blocks of «Devices» (`params` of a block in `builder.json`,
 * `layout.devices.params` of the theme entry).
 *
 * «Places» (`summary`): the status — its form, where it stands and, for every state, a
 * text, an icon and a colour of the theme's own —, the line «3 of 5» and the glass figure of
 * the view «Stage».
 * «Devices» (`list`): what a device shows, in order, its icon, the actions a card keeps and
 * how the shelf draws the free places. What a theme leaves out is as the core draws it.
 * Mirrors `backend/config/webapp_theme_devices.py` (the reading) and
 * `backend/config/theme_packages/builder_devices.py` (the strict schema).
 */
import { isThemeGlass } from "../appearance/art/themeArt";

export const DEVICE_FIELDS = [
  "platform",
  "client",
  "model",
  "type",
  "last_active",
  "created",
  "hwid",
] as const;
export type DeviceField = (typeof DEVICE_FIELDS)[number];
export const DEVICE_ACTIONS = ["rename", "disconnect"] as const;
export type DeviceAction = (typeof DEVICE_ACTIONS)[number];
export const FREE_PLACES = ["one", "none", "each"] as const;
export type FreePlaces = (typeof FREE_PLACES)[number];
export const STATUS_FORMS = ["text", "badge", "strip", "dot", "none"] as const;
export type StatusForm = (typeof STATUS_FORMS)[number];
export const STATUS_PLACES = ["below", "heading"] as const;
export type StatusPlace = (typeof STATUS_PLACES)[number];
/** The states a theme words; while the data are pending the status is the core's. */
export const STATUS_STATES = ["available", "reached", "unlimited"] as const;
export type StatusState = (typeof STATUS_STATES)[number];
export const STATUS_COLORS = ["accent", "success", "warning", "danger", "muted"] as const;
export type StatusColor = (typeof STATUS_COLORS)[number];

export const STATUS_TEXT_LIMIT = 120;
// One plain line: no markup, no control characters.
// eslint-disable-next-line no-control-regex
const TEXT = /^[^<>\u0000-\u001f\u007f\u2028\u2029]*$/;
const ICON = /^[A-Z][A-Za-z0-9]{0,39}$/;
const OWN_COLOR = /^#[0-9a-f]{6}$/;

/** The status in one state; unset, the core's localised text, its icon and colour. */
export type BuilderStatusState = {
  /** Takes `{free}`, `{used}` and `{limit}`. */
  text?: string;
  /** A name of the shop's icon set (`components/ui/icons.ts`). */
  icon?: string;
  /** A colour role (`STATUS_COLORS`) or `#rrggbb`. */
  color?: string;
};

export type BuilderStatusStates = {
  available?: BuilderStatusState;
  reached?: BuilderStatusState;
  unlimited?: BuilderStatusState;
};

export type BuilderDevicesStatus = {
  form?: StatusForm;
  /** Beside the heading only the badge and the dot stand. */
  place?: StatusPlace;
  states?: BuilderStatusStates;
};

export type BuilderDeviceField = {
  type: DeviceField;
  hidden?: boolean;
};

/** `params` of the blocks «Places» (`status`, `count`, `figure`) and «Devices» (the rest). */
export type BuilderDevicesParams = {
  status?: BuilderDevicesStatus;
  /** «3 of 5»; unset, shown. */
  count?: boolean;
  /** The glass figure of «Stage», `builtin:<name>`; unset, the phones. */
  figure?: string;
  /** The free places of the shelf: one tile (unset), none or one for each. */
  free?: FreePlaces;
  /** What a device shows, in order; unset, what the view shows in the core. */
  fields?: BuilderDeviceField[];
  icon?: boolean;
  /** The actions on a card itself; the rest are in the device's window. */
  actions?: DeviceAction[];
};

export type SummaryParams = Pick<BuilderDevicesParams, "status" | "count" | "figure">;
export type ListParams = {
  free?: FreePlaces;
  fields?: DeviceField[];
  icon?: false;
  actions?: DeviceAction[];
};
/** `layout.devices.params`. */
export type DevicesParams = { summary?: SummaryParams; list?: ListParams };

type Raw = Record<string, unknown>;
const record = (value: unknown): Raw =>
  value && typeof value === "object" && !Array.isArray(value) ? (value as Raw) : {};
const oneOf = <T extends string>(value: unknown, all: readonly T[]): T | undefined =>
  (all as readonly unknown[]).includes(value) ? (value as T) : undefined;
const known = <T extends string>(value: unknown, all: readonly T[]): T[] | undefined =>
  Array.isArray(value)
    ? [...new Set(value.filter((item): item is T => oneOf(item, all) !== undefined))]
    : undefined;
/** Without the values that are not set. */
const set = <T extends object>(value: T): T =>
  Object.fromEntries(Object.entries(value).filter(([, item]) => item !== undefined)) as T;
const own = <T extends object>(value: T): T | undefined =>
  Object.keys(value).length ? value : undefined;

export function isStatusColor(value: unknown): value is string {
  return (
    oneOf(value, STATUS_COLORS) !== undefined ||
    (typeof value === "string" && OWN_COLOR.test(value))
  );
}
/** One plain line of a theme: what the server takes (`BuilderStatusState.text`). */
export function isStatusText(value: string): boolean {
  return value.length <= STATUS_TEXT_LIMIT && TEXT.test(value);
}

function readState(value: unknown): BuilderStatusState | undefined {
  const raw = record(value);
  return own(
    set({
      text:
        typeof raw.text === "string" && raw.text && isStatusText(raw.text) ? raw.text : undefined,
      icon: typeof raw.icon === "string" && ICON.test(raw.icon) ? raw.icon : undefined,
      color: isStatusColor(raw.color) ? raw.color : undefined,
    })
  );
}

/** `layout.devices.params` read leniently: what is not known is dropped. */
export function readDevicesParams(value: unknown): DevicesParams {
  const { summary: rawSummary, list: rawList } = record(value);
  const summary = record(rawSummary);
  const list = record(rawList);
  const status = record(summary.status);
  const states = record(status.states);
  return set({
    summary: own(
      set({
        status: own(
          set({
            form: oneOf(status.form, STATUS_FORMS),
            place: oneOf(status.place, STATUS_PLACES),
            states: own(
              set(
                Object.fromEntries(
                  STATUS_STATES.map((state) => [state, readState(states[state])])
                ) as BuilderStatusStates
              )
            ),
          })
        ),
        count: typeof summary.count === "boolean" ? summary.count : undefined,
        figure: isThemeGlass(summary.figure) ? summary.figure : undefined,
      })
    ),
    list: own(
      set({
        free: oneOf(list.free, FREE_PLACES),
        fields: known(list.fields, DEVICE_FIELDS),
        icon: list.icon === false ? (false as const) : undefined,
        actions: known(list.actions, DEVICE_ACTIONS),
      })
    ),
  });
}

/** `layout.devices.params` a list of blocks gives, as `devices_params_layout()`. */
export function devicesParamsLayout(
  blocks: readonly { type: string; params?: unknown }[]
): Record<string, unknown> | undefined {
  const out: Record<string, unknown> = {};
  for (const block of blocks) {
    const { fields, status, icon, ...rest } = record(block.params) as BuilderDevicesParams;
    const params = set({
      ...rest,
      status: status && statusLayout(status),
      fields: fields?.filter((field) => !field.hidden).map((field) => field.type),
      icon: icon === false ? false : undefined,
    });
    if (Object.keys(params).length) out[block.type] = params;
  }
  return own(out);
}

function statusLayout(status: BuilderDevicesStatus): BuilderDevicesStatus | undefined {
  const states = Object.fromEntries(
    Object.entries(status.states || {}).flatMap(([state, value]) => {
      const text = value?.text?.trim() || undefined;
      const kept = own(set({ ...value, text }));
      return kept ? [[state, kept]] : [];
    })
  ) as BuilderStatusStates;
  return own(set({ ...status, states: own(states) }));
}
