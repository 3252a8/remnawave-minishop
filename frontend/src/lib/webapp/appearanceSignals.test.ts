import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { activeSignals, appearanceState, signalAppearance } from "./appearanceSignals.svelte";

describe("the signals plugins give the look", () => {
  const stored = new Map<string, string>();
  const localStorage = {
    getItem: (key: string) => stored.get(key) ?? null,
    setItem: (key: string, value: string) => void stored.set(key, value),
    removeItem: (key: string) => void stored.delete(key),
  };
  beforeEach(() => vi.stubGlobal("window", { localStorage }));
  afterEach(() => {
    appearanceState.signals = {};
    stored.clear();
    vi.unstubAllGlobals();
  });

  it("go on until they end, by the plugin's name, and are remembered", () => {
    const until = new Date(Date.now() + 60_000).toISOString();
    signalAppearance("bonus-wheel", "holiday", { until, shape: "heart" });
    expect(activeSignals()).toEqual({
      "bonus-wheel.holiday": { until: Date.parse(until), shape: "heart" },
    });
    expect(localStorage.getItem("rw_webapp_appearance_signals_v1")).toContain("holiday");
    signalAppearance("bonus-wheel", "holiday", null);
    expect(activeSignals()).toEqual({});
  });

  it("drop an ended event, a strange shape and a bad name", () => {
    signalAppearance("wheel", "sale", { until: Date.now() - 1, shape: "heart" });
    expect(activeSignals()).toEqual({});
    signalAppearance("wheel", "sale", { shape: "unicorn" });
    expect(activeSignals()["wheel.sale"].shape).toBeUndefined();
    expect(() => signalAppearance("wheel", "Bad Name", null)).toThrow("invalid_appearance_signal");
  });
});
