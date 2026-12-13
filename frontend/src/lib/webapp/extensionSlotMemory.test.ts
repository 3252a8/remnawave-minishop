import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { cleanBox, rememberSlots, rememberedSlots } from "./extensionSlotMemory";

function stubStorage() {
  const items = new Map<string, string>();
  vi.stubGlobal("localStorage", {
    getItem: (key: string) => items.get(key) ?? null,
    setItem: (key: string, value: string) => items.set(key, value),
    removeItem: (key: string) => items.delete(key),
  });
  return items;
}

const event = { id: "wheel:event-banner", after: false, h: 50, mt: "0px", mb: "10px" };
const spin = { id: "wheel:free-spin", after: false, h: 46, mt: "0px", mb: "10px" };

describe("extension slot memory", () => {
  let items: Map<string, string>;
  beforeEach(() => {
    items = stubStorage();
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("returns the blocks of a target for the same account and window width", () => {
    rememberSlots("42", "user.home.summary", 390, [event, spin]);
    expect(rememberedSlots("42", "user.home.summary", 390)).toEqual([event, spin]);
    expect(rememberedSlots("42", "user.home.summary", 391)).toEqual([]);
    expect(rememberedSlots("43", "user.home.summary", 390)).toEqual([]);
    expect(rememberedSlots("", "user.home.summary", 390)).toEqual([]);
  });

  it("keeps other targets at the same width and drops them at another", () => {
    rememberSlots("42", "user.home.summary", 390, [event]);
    rememberSlots("42", "user.invite.cards", 390, [{ ...spin, after: true }]);
    expect(rememberedSlots("42", "user.home.summary", 390)).toEqual([event]);
    rememberSlots("42", "user.invite.cards", 1280, [{ ...spin, after: true }]);
    expect(rememberedSlots("42", "user.home.summary", 1280)).toEqual([]);
    expect(rememberedSlots("42", "user.invite.cards", 1280)).toEqual([{ ...spin, after: true }]);
  });

  it("forgets a target without blocks and the record without targets", () => {
    rememberSlots("42", "user.home.summary", 390, [event]);
    rememberSlots("42", "user.home.summary", 390, []);
    expect(rememberedSlots("42", "user.home.summary", 390)).toEqual([]);
    expect(items.size).toBe(0);
  });

  it("stores only sizes it can apply as they are", () => {
    expect(cleanBox({ h: 0 })).toBeNull();
    expect(cleanBox({ h: 5000 })).toBeNull();
    expect(cleanBox({ h: Number.NaN })).toBeNull();
    expect(cleanBox({ h: 12.345, mt: "1rem", mb: "-4px" })).toEqual({
      h: 12.35,
      mt: "0px",
      mb: "-4px",
    });
    items.set(
      "minishop:extension-slots:42",
      JSON.stringify({
        w: 390,
        targets: {
          "user.home.summary": [
            { id: "Bad id", h: 40, mt: "0px", mb: "0px" },
            { id: "wheel:event-banner", h: 50, mt: "0px; color:red", mb: "10px" },
          ],
        },
      })
    );
    expect(rememberedSlots("42", "user.home.summary", 390)).toEqual([
      { id: "wheel:event-banner", after: false, h: 50, mt: "0px", mb: "10px" },
    ]);
  });

  it("ignores invalid target maps and duplicate block identities", () => {
    const key = "minishop:extension-slots:42";
    items.set(key, JSON.stringify({ w: 390, targets: null }));
    expect(rememberedSlots("42", "user.home.summary", 390)).toEqual([]);
    items.set(
      key,
      JSON.stringify({ w: 390, targets: { "user.home.summary": [event, event, spin] } })
    );
    expect(rememberedSlots("42", "user.home.summary", 390)).toEqual([event, spin]);
  });

  it("ignores unreadable records and works without storage", () => {
    items.set("minishop:extension-slots:42", "{not json");
    expect(rememberedSlots("42", "user.home.summary", 390)).toEqual([]);
    vi.stubGlobal("localStorage", {
      getItem: () => {
        throw new Error("denied");
      },
      setItem: () => {
        throw new Error("denied");
      },
      removeItem: () => undefined,
    });
    expect(() => rememberSlots("42", "user.home.summary", 390, [event])).not.toThrow();
    expect(rememberedSlots("42", "user.home.summary", 390)).toEqual([]);
  });
});
