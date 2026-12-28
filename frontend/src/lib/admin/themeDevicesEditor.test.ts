import { describe, expect, it } from "vitest";
import type { ThemeBuilder } from "$lib/theme/builder";
import {
  DEVICE_FIELDS,
  STATUS_COLORS,
  STATUS_FORMS,
  STATUS_STATES,
} from "$lib/theme/devicesParams";
import { DEVICE_ACTIONS, FREE_PLACES, STATUS_PLACES } from "$lib/theme/devicesParams";
import { statusTextKey } from "$lib/webapp/devicesStatus";
import en from "../../../../locales/en.json";
import ru from "../../../../locales/ru.json";
import {
  deviceFieldRows,
  devicesParamsOf,
  movedField,
  toggledAction,
  toggledField,
  withDevicesParam,
  writtenFields,
} from "./themeDevicesEditor";
import { SCREEN_PRESETS } from "./themeScreenPresets";
import { withScreenDesktop } from "./themeScreenEditor";

const base: ThemeBuilder = { schema_version: 1, theme_api: 2, based_on: "dark" };

describe("the parameters of «Devices» in the editor", () => {
  it("are no difference once the fields are as the core shows them again", () => {
    const rows = deviceFieldRows({}, "cards");
    const lower = movedField(rows, 0, 1);
    expect(writtenFields(lower, "cards")).toEqual(lower);
    expect(writtenFields(movedField(lower, 1, 0), "cards")).toBeUndefined();
    const off = toggledField(rows, rows[0].type);
    expect(writtenFields(toggledField(off, rows[0].type), "cards")).toBeUndefined();
  });

  it("are written into the block and leave with their last value", () => {
    const set = withDevicesParam(base, "phone", "summary", "status.form", "badge");
    expect(devicesParamsOf(set, "phone", "summary")).toEqual({ status: { form: "badge" } });
    expect(devicesParamsOf(set, "phone", "list")).toEqual({});
    const own = withDevicesParam(set, "phone", "summary", "status.states.reached.text", "Full");
    expect(devicesParamsOf(own, "phone", "summary").status?.states).toEqual({
      reached: { text: "Full" },
    });
    const back = withDevicesParam(set, "phone", "summary", "status.form", undefined);
    // The list says no more than the core's own: it is not written.
    expect(back.screens?.cabinet?.devices?.blocks).toBeUndefined();
    // «Off» is a value of its own.
    const off = withDevicesParam(base, "phone", "summary", "count", false);
    expect(devicesParamsOf(off, "phone", "summary")).toEqual({ count: false });
  });

  it("a computer's list starts with the phone's and then has its own", () => {
    const phone = withDevicesParam(base, "phone", "list", "free", "each");
    const both = withScreenDesktop(phone, "devices", true);
    expect(devicesParamsOf(both, "desktop", "list")).toEqual({ free: "each" });
    const own = withDevicesParam(both, "desktop", "list", "free", "none");
    expect(devicesParamsOf(own, "phone", "list")).toEqual({ free: "each" });
  });

  it("the fields start from what the view shows, are moved and hidden in place", () => {
    const rows = deviceFieldRows({}, "list");
    expect(rows.map((row) => row.type)).toEqual([
      "last_active",
      "model",
      "client",
      "platform",
      "type",
      "created",
      "hwid",
    ]);
    expect(rows.filter((row) => !row.hidden)).toHaveLength(4);
    expect(toggledField(rows, "client")[2]).toEqual({ type: "client", hidden: true });
    expect(toggledField(rows, "hwid")[6]).toEqual({ type: "hwid" });
    expect(movedField(rows, 6, 0)[0].type).toBe("hwid");
    expect(deviceFieldRows({ fields: [{ type: "hwid" }] }, "list")).toHaveLength(7);
  });

  it("an action leaves the card and comes back; both are the core's own", () => {
    expect(toggledAction({}, "disconnect", false)).toEqual(["rename"]);
    expect(toggledAction({ actions: ["rename"] }, "rename", false)).toEqual([]);
    expect(toggledAction({ actions: ["rename"] }, "disconnect", true)).toBeUndefined();
  });

  it("a starting layout never shows the devices twice: no seats over a list of them", () => {
    const views = SCREEN_PRESETS.devices.map(({ id, blocks }) => [
      id,
      ...blocks.filter((block) => block.type !== "topup").map((block) => block.variant),
    ]);
    expect(views).toEqual([
      ["cards", undefined, undefined],
      ["stage", "stage", "shelf"],
      ["number", "number", "list"],
      ["focus", "line", "focus"],
    ]);
    // The button for more places is a part of their card in each.
    for (const { blocks } of SCREEN_PRESETS.devices)
      expect(blocks.map((block) => block.type)).toEqual(["summary", "topup", "list"]);
  });

  it("the figure of the stage is the phones until another is chosen", () => {
    const chosen = withDevicesParam(base, "phone", "summary", "figure", "builtin:router");
    expect(devicesParamsOf(chosen, "phone", "summary")).toEqual({ figure: "builtin:router" });
    const back = withDevicesParam(chosen, "phone", "summary", "figure", undefined);
    expect(devicesParamsOf(back, "phone", "summary")).toEqual({});
  });

  // The keys are put together, so the guard over literal keys does not see them.
  it.each([
    ["ru", ru as Record<string, string>],
    ["en", en as Record<string, string>],
  ])("has every name in %s", (_language, locale) => {
    const name = (key: string) => `admin_theme_builder_devices_${key}`;
    const keys = [
      ...DEVICE_FIELDS.map((item) => name(`field_${item}`)),
      ...["model", "type"].map((item) => name(`field_${item}_hint`)),
      ...["drag", "up", "down", "hide", "show"].map((item) => name(`field_${item}`)),
      ...DEVICE_ACTIONS.map((item) => name(`action_${item}`)),
      ...FREE_PLACES.map((item) => name(`free_${item}`)),
      ...STATUS_FORMS.map((item) => name(`status_form_${item}`)),
      ...STATUS_PLACES.map((item) => name(`status_place_${item}`)),
      ...STATUS_STATES.map((item) => name(`status_state_${item}`)),
      ...["core", ...STATUS_COLORS, "own"].map((item) => name(`status_color_${item}`)),
      ...[
        "free",
        "free_hint",
        "fields",
        "fields_note",
        "fields_note_card",
        "icon",
        "focus_note",
      ].map(name),
      ...[
        "action_hint",
        "action_hint_list",
        "count",
        "count_off",
        "figure",
        "status",
        "status_place",
        "status_state",
      ].map(name),
      ...["state_hint", "text", "text_core", "text_hint", "text_reached_hint", "text_wrong"].map(
        (item) => name(`status_${item}`)
      ),
      ...["icon", "icon_choose", "icon_core", "color"].map((item) => name(`status_${item}`)),
      ...STATUS_STATES.flatMap((state) => STATUS_FORMS.map((form) => statusTextKey(form, state))),
      ...["phone", "tablet", "laptop", "desktop", "tv", "router"].map(
        (item) => `wa_devices_type_${item}`
      ),
      ...["platform", "client", "model", "type", "created"].map(
        (item) => `wa_devices_field_${item}`
      ),
    ];
    expect(keys.filter((key) => !locale[key]?.trim())).toEqual([]);
  });
});
