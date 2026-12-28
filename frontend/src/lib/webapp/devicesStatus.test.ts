import { describe, expect, it } from "vitest";
import { filledStatusText, shownStatus } from "./devicesStatus";

const t = (key: string) => key;
const places = { used: 3, limit: 5 };

describe("the status of the places", () => {
  it("is the core's sentence without a theme's settings", () => {
    expect(shownStatus(undefined, "available", places, t)).toEqual({
      form: "text",
      place: "below",
      text: "wa_devices_progress_available",
      icon: "",
      color: "",
      ground: "",
      sentence: true,
    });
  });

  it("is a few words on a badge, with the icon and the colour of the state", () => {
    const status = shownStatus({ form: "badge", place: "heading" }, "reached", places, t);
    expect(status).toMatchObject({
      place: "heading",
      text: "wa_devices_status_reached",
      icon: "TriangleAlert",
      color: "var(--warning-text)",
      ground: "var(--warning)",
      sentence: false,
    });
    // Only the badge and the dot stand by the heading.
    expect(shownStatus({ form: "strip", place: "heading" }, "available", places, t)).toMatchObject({
      place: "below",
      sentence: true,
    });
    expect(shownStatus({ form: "dot" }, "available", places, t).icon).toBe("");
  });

  it("takes the theme's own text, icon and colour of a state", () => {
    const states = { available: { text: "{free} of {limit}", icon: "Zap", color: "#ff6b8b" } };
    expect(shownStatus({ form: "strip", states }, "available", places, t)).toMatchObject({
      text: "2 of 5",
      icon: "Zap",
      color: "#ff6b8b",
      ground: "#ff6b8b",
      sentence: false,
    });
    expect(shownStatus({ form: "strip", states }, "unlimited", places, t).text).toBe(
      "wa_devices_progress_unlimited"
    );
  });

  it("says the screen's own sentence at the limit where there is room for one", () => {
    const text = (form: "text" | "strip" | "badge", states = {}) =>
      shownStatus({ form, states }, "reached", places, t, "Get more places").text;
    expect(text("text")).toBe("Get more places");
    expect(text("strip")).toBe("Get more places");
    expect(text("badge")).toBe("wa_devices_status_reached");
    expect(text("strip", { reached: { text: "Full" } })).toBe("Full");
  });

  it("says the words of a view that has numbers of its own, whatever the form", () => {
    const text = (form: "text" | "strip" | "badge", states = {}) =>
      shownStatus({ form, states }, "available", places, t, "", "Free: 2");
    for (const form of ["text", "strip", "badge"] as const)
      expect(text(form)).toMatchObject({ text: "Free: 2", sentence: false });
    expect(text("badge", { available: { text: "Room for {free}" } }).text).toBe("Room for 2");
  });

  it("fills the numbers in and nothing else", () => {
    expect(filledStatusText("{used}/{limit} {free} {x} $&", places)).toBe("3/5 2 {x} $&");
    expect(filledStatusText("{free} {limit}", { used: 3, limit: null })).toBe("∞ ∞");
    expect(filledStatusText("{free}", { used: 7, limit: 5 })).toBe("0");
  });
});
