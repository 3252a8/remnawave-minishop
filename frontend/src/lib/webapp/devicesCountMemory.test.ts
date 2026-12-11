import { beforeEach, describe, expect, it } from "vitest";

import {
  DEVICE_PLACEHOLDERS_MAX,
  rememberDevicesCount,
  rememberedDevicesCount,
} from "./devicesCountMemory";

beforeEach(() => {
  const store = new Map<string, string>();
  Object.defineProperty(globalThis, "window", {
    configurable: true,
    value: {
      localStorage: {
        getItem: (key: string) => store.get(key) ?? null,
        setItem: (key: string, value: string) => void store.set(key, value),
        removeItem: (key: string) => void store.delete(key),
      },
    },
  });
});

describe("devicesCountMemory", () => {
  it("remembers the count per account, up to what fits the first screen", () => {
    rememberDevicesCount("1", 2);
    rememberDevicesCount("2", 12);
    expect(rememberedDevicesCount("1")).toBe(2);
    expect(rememberedDevicesCount("2")).toBe(DEVICE_PLACEHOLDERS_MAX);
    expect(rememberedDevicesCount("3")).toBe(0);
  });

  it("forgets an account without devices and ignores anything but a count", () => {
    rememberDevicesCount("1", 2);
    rememberDevicesCount("1", 0);
    rememberDevicesCount("1", -1);
    rememberDevicesCount("", 4);
    expect(rememberedDevicesCount("1")).toBe(0);
    expect(rememberedDevicesCount("")).toBe(0);
  });
});
