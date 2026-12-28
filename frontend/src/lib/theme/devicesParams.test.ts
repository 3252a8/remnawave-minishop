import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

import type { BuilderDevices } from "./builder";
import { devicesParamsLayout, isStatusText, readDevicesParams } from "./devicesParams";
import { screenLayoutFields } from "./screensBuilder";

// Shared with tests/unit/test_theme_devices_params.py: both sides compile it alike.
const fixture = JSON.parse(
  readFileSync(
    new URL("../../../../tests/fixtures/themes/devices-params.json", import.meta.url),
    "utf8"
  )
) as { devices: BuilderDevices; params: unknown; desktop_params: unknown };

describe("the parameters of «Devices»", () => {
  it("compile into the entry as the server compiles them, and are read back", () => {
    const layout = screenLayoutFields({ devices: fixture.devices }, "devices") as {
      params: unknown;
      desktop: { params: unknown };
    };
    expect(layout.params).toEqual(fixture.params);
    expect(layout.desktop.params).toEqual(fixture.desktop_params);
    expect(readDevicesParams(layout.params)).toEqual(fixture.params);
  });

  it("leave no field without values of their own", () => {
    expect(
      devicesParamsLayout([{ type: "summary" }, { type: "list", params: { icon: true } }])
    ).toBeUndefined();
  });

  it("are read leniently: what is not known is dropped", () => {
    expect(
      readDevicesParams({
        summary: {
          count: "yes",
          figure: "builtin:wave",
          status: {
            form: "ribbon",
            states: {
              available: { text: "<i>x</i>", icon: "Zap", color: "gold" },
              reached: { text: "Full", icon: "zap" },
              paused: { text: "x" },
              unlimited: [],
            },
          },
        },
        list: { free: {}, fields: ["client", "battery", 7, "client"], icon: 0, actions: "rename" },
      })
    ).toEqual({
      summary: { status: { states: { available: { icon: "Zap" }, reached: { text: "Full" } } } },
      list: { fields: ["client"] },
    });
    expect(readDevicesParams(["x"])).toEqual({});
    expect(readDevicesParams(undefined)).toEqual({});
  });

  it("take one plain line for a text", () => {
    expect(isStatusText("Свободно {free} из {limit}")).toBe(true);
    for (const wrong of ["<b>x</b>", "two\nlines", "x".repeat(121)])
      expect(isStatusText(wrong)).toBe(false);
  });
});
