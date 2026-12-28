/**
 * What a device shows in the list of «Devices» (`layout.devices.params.list.fields`): the
 * fields of the devices API a theme chose, in its order. Without a choice every view shows
 * what the core shows there. A field a device has no data for is left out.
 */
import type { DeviceField } from "$lib/theme/devicesParams";
import { deviceClientLabel } from "./deviceClient.js";
import { activityAgo, activityTime } from "./devicesViews";
import type { DeviceView, Translate } from "./types.js";

export type DevicesListView = "cards" | "list" | "shelf" | "focus";

/** `router`: the core names the type of a router only; a theme's `type` names every one. */
type ShownField = DeviceField | "router";

const LINE: readonly ShownField[] = ["model", "client", "router", "platform"];
/** The same as facts of their own; that it is a router the drawing says. */
const FACTS: readonly DeviceField[] = ["model", "client", "platform"];
const CORE_FIELDS: Record<DevicesListView, readonly ShownField[]> = {
  cards: [...LINE, "last_active", "hwid"],
  list: ["last_active", ...FACTS],
  shelf: ["last_active"],
  focus: ["last_active", ...FACTS],
};

/** The fields a view shows in the core, for the editor's list. */
export function coreDeviceFields(view: DevicesListView): DeviceField[] {
  return CORE_FIELDS[view].filter((field): field is DeviceField => field !== "router");
}

/** Fields that stand on a card with their name before them. */
const LABELLED: readonly ShownField[] = ["last_active", "created", "hwid"];

export type DeviceFieldsContext = { t: Translate; language: string; now: number };

const TYPES = ["phone", "tablet", "laptop", "desktop", "tv", "router"];

/** The name the customer gave a device, or its own. */
export const deviceName = (device: DeviceView, t: Translate): string =>
  device.display_name || t("wa_device_fallback_name", { index: device.index });

/** How long ago a device was there, «3 days ago»; "" without the data. */
export function deviceAgo(
  device: DeviceView,
  { language, now }: Pick<DeviceFieldsContext, "language" | "now">
): string {
  const time = activityTime(device);
  if (time === null) return "";
  const { value, unit } = activityAgo(time, now);
  return new Intl.RelativeTimeFormat(language || undefined, { numeric: "auto" }).format(
    -value,
    unit
  );
}

/** The value of a field; `short` for a line of a row or a tile. */
function fieldValue(
  device: DeviceView,
  field: ShownField,
  { t, language, now }: DeviceFieldsContext,
  short: boolean
): string {
  switch (field) {
    case "platform":
      return device.platform_label || "";
    case "client":
      return deviceClientLabel(device.user_agent);
    case "model":
      // The name of a device that was not renamed is its model already.
      return device.custom_name ? String(device.default_name || "") : "";
    case "router":
      return device.device_type === "router" ? t("wa_devices_type_router") : "";
    case "type":
      return TYPES.includes(String(device.device_type))
        ? t(`wa_devices_type_${device.device_type}`)
        : "";
    case "last_active":
      return short ? deviceAgo(device, { language, now }) : device.last_connected_at_text || "";
    case "created": {
      const text = String(device.created_at_text || "");
      if (!text || !short) return text;
      return t("wa_devices_added_on", { date: text.split(" ")[0] });
    }
    case "hwid": {
      const hwid = String(device.hwid_short || "");
      if (!hwid || !short) return hwid;
      return `HWID ${hwid.length > 16 ? `${hwid.slice(0, 6)}…${hwid.slice(-4)}` : hwid}`;
    }
  }
}

/** A field of a device as the views of a theme show it: a fact with its name for a screen reader. */
export type DeviceFact = { field: DeviceField; text: string; label: string };

/**
 * The fields of a row, a tile or a close-up, in order, those the device has data for; a
 * device without any of them says its platform. None chosen, none shown.
 */
export function deviceFacts(
  device: DeviceView,
  fields: readonly DeviceField[] | undefined,
  view: DevicesListView,
  context: DeviceFieldsContext
): DeviceFact[] {
  const shown = fields ?? coreDeviceFields(view);
  const fact = (field: DeviceField): DeviceFact => ({
    field,
    text: fieldValue(device, field, context, true),
    // «HWID …» and «added …» say themselves what they are.
    label: field === "created" || field === "hwid" ? "" : context.t(LABEL_KEYS[field]),
  });
  const facts = shown.map(fact).filter(({ text }) => text);
  if (facts.length || !shown.length) return facts;
  const platform = fact("platform");
  return [{ ...platform, text: platform.text || context.t("wa_devices_platform_unknown") }];
}

export type DeviceCardRow = { field: DeviceField; label: string; value: string };
export type DeviceCardFields = { line: string; rows: DeviceCardRow[] };

const LABEL_KEYS: Record<DeviceField, string> = {
  platform: "wa_devices_field_platform",
  client: "wa_devices_field_client",
  model: "wa_devices_field_model",
  type: "wa_devices_field_type",
  last_active: "wa_devices_last_connected_at",
  created: "wa_devices_field_created",
  hwid: "",
};

/**
 * The fields of a card from top to bottom: those before the first date or HWID are the line
 * under the name, the rest are rows with their names — so the order of the list is the
 * order on the card.
 */
export function deviceCardFields(
  device: DeviceView,
  fields: readonly DeviceField[] | undefined,
  context: DeviceFieldsContext
): DeviceCardFields {
  const shown: readonly ShownField[] = fields ?? CORE_FIELDS.cards;
  const first = shown.findIndex((field) => LABELLED.includes(field));
  const head = first < 0 ? shown : shown.slice(0, first);
  const line = head.map((field) => fieldValue(device, field, context, false)).filter(Boolean);
  return {
    line:
      line.join(" · ") ||
      (head.includes("platform") ? context.t("wa_devices_platform_unknown") : ""),
    rows: (first < 0 ? [] : (shown.slice(first) as DeviceField[]))
      .map((field) => ({
        field,
        label: field === "hwid" ? "HWID" : context.t(LABEL_KEYS[field]),
        value: fieldValue(device, field, context, false),
      }))
      .filter((row) => row.value),
  };
}
