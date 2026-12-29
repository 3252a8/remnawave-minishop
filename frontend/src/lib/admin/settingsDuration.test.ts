import { describe, expect, it } from "vitest";
import { durationUnitOf, isDurationSetting, toSeconds } from "./settingsDuration";

describe("settings in seconds", () => {
  it.each([
    [2592000, "days"],
    [86400, "hours"],
    [900, "minutes"],
    [90, "seconds"],
    [0, "seconds"],
    ["", "seconds"],
    [0.5, "seconds"],
  ])("shows %s in %s", (value, unit) => expect(durationUnitOf(value)).toBe(unit));

  it("stores seconds whatever the unit", () => {
    expect(toSeconds("1,5", "minutes")).toBe(90);
    expect(toSeconds("30", "days")).toBe(2592000);
    expect(toSeconds(" ", "hours")).toBe("");
    expect(toSeconds("abc", "hours")).toBe("");
  });

  it("takes only numbers kept in seconds", () => {
    expect(isDurationSetting({ key: "A_SECONDS", label: "", type: "int" })).toBe(true);
    expect(isDurationSetting({ key: "A_MINUTES", label: "", type: "int" })).toBe(false);
    expect(isDurationSetting({ key: "A_SECONDS", label: "", type: "string" })).toBe(false);
  });
});
