import { describe, expect, it } from "vitest";
import { DEVICE_FIELDS } from "$lib/theme/devicesParams";
import {
  coreDeviceFields,
  deviceCardFields,
  deviceFacts,
  type DevicesListView,
} from "./deviceFields";
import type { DeviceView } from "./types.js";

const now = Date.parse("2026-12-23T12:00:00Z");
const context = {
  t: (key: string, params?: Record<string, unknown>) =>
    params?.date ? `${key}:${params.date}` : key,
  language: "en",
  now,
};
const device = (fields: Record<string, unknown> = {}) =>
  ({
    index: 1,
    display_name: "Work phone",
    custom_name: "Work phone",
    default_name: "Pixel 9",
    platform_label: "Android 15",
    user_agent: "v2rayNG/1.9.35",
    device_type: "phone",
    created_at_text: "16.05.2026 04:00",
    last_connected_at: "2026-12-23T11:00:00Z",
    last_connected_at_text: "23.12.2026 11:00",
    hwid_short: "0123456789abcdef0123456789abcdef",
    ...fields,
  }) as unknown as DeviceView;
const bare = device({
  custom_name: null,
  default_name: "",
  platform_label: "",
  user_agent: "",
  device_type: "unknown",
  created_at_text: "",
  last_connected_at: null,
  last_connected_at_text: "",
  hwid_short: "",
});

describe("what a device shows", () => {
  it("is what each view of the core shows until a theme chooses", () => {
    const line = ["Pixel 9", "v2rayNG 1.9.35", "Android 15"];
    const notes = (view: DevicesListView, own = {}) =>
      deviceFacts(device(own), undefined, view, context).map((fact) => fact.text);
    expect(notes("list")).toEqual(["1 hour ago", ...line]);
    expect(notes("focus")).toEqual(["1 hour ago", ...line]);
    expect(notes("shelf")).toEqual(["1 hour ago"]);
    expect(notes("shelf", { last_connected_at: null })).toEqual(["Android 15"]);
    // That it is a router the drawing says.
    expect(notes("list", { device_type: "router", custom_name: null })).toEqual([
      "1 hour ago",
      "v2rayNG 1.9.35",
      "Android 15",
    ]);
    // «1 hour ago» alone does not say of what.
    expect(deviceFacts(device(), undefined, "shelf", context)).toEqual([
      { field: "last_active", text: "1 hour ago", label: "wa_devices_last_connected_at" },
    ]);
    expect(deviceCardFields(device(), undefined, context)).toEqual({
      line: line.join(" · "),
      rows: [
        {
          field: "last_active",
          label: "wa_devices_last_connected_at",
          value: "23.12.2026 11:00",
        },
        { field: "hwid", label: "HWID", value: "0123456789abcdef0123456789abcdef" },
      ],
    });
    // The core names a router only.
    expect(
      deviceCardFields(device({ device_type: "router", custom_name: null }), undefined, context)
        .line
    ).toBe("v2rayNG 1.9.35 · wa_devices_type_router · Android 15");
  });

  it("follows the theme's order and skips what the device has no data for", () => {
    expect(
      deviceFacts(
        device({ last_connected_at: null }),
        ["created", "last_active", "type", "hwid"],
        "list",
        context
      ).map((fact) => fact.text)
    ).toEqual(["wa_devices_added_on:16.05.2026", "wa_devices_type_phone", "HWID 012345…cdef"]);
    expect(deviceFacts(device(), [], "list", context)).toEqual([]);
    for (const view of ["list", "shelf", "focus"] as DevicesListView[])
      expect(deviceFacts(bare, DEVICE_FIELDS, view, context).map((fact) => fact.text)).toEqual([
        "wa_devices_platform_unknown",
      ]);
  });

  it("puts on a card the fields before a date in the line and the rest as named rows", () => {
    const fields = deviceCardFields(device(), ["client", "created", "platform"], context);
    expect(fields.line).toBe("v2rayNG 1.9.35");
    expect(fields.rows).toEqual([
      { field: "created", label: "wa_devices_field_created", value: "16.05.2026 04:00" },
      { field: "platform", label: "wa_devices_field_platform", value: "Android 15" },
    ]);
    expect(deviceCardFields(device(), [], context)).toEqual({ line: "", rows: [] });
    expect(deviceCardFields(bare, ["hwid"], context)).toEqual({ line: "", rows: [] });
  });

  it("offers the editor the fields of every view", () => {
    expect(coreDeviceFields("cards")).toEqual([
      "model",
      "client",
      "platform",
      "last_active",
      "hwid",
    ]);
    expect(coreDeviceFields("shelf")).toEqual(["last_active"]);
  });
});
