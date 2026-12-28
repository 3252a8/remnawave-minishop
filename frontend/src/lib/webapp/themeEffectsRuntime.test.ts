import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createThemeEffectsRuntime, type ThemeEffectDescriptor } from "./themeEffectsRuntime";
import type { ThemeEffectContext, ThemeEffectInstance } from "./themeEffectsSdk";

const digest = "a".repeat(64);
const descriptor: ThemeEffectDescriptor = {
  key: "sample",
  digest,
  effects_digest: digest,
  lease_seconds: 60,
  entry: `/api/theme-effects/assets/sample/${digest}/main.js`,
  styles: [],
  assets: {},
  manifest: {
    api_version: 1,
    runtime: "trusted-dom",
    entry: "main.js",
    description: {},
    targets: ["shell.background"],
  },
};
const context: ThemeEffectContext = {
  variant: "dark",
  colors: {},
  language: "ru",
  reducedMotion: false,
  screen: "home",
  sub: "active",
  traffic: "ok",
};

async function running(instance: ThemeEffectInstance) {
  const seen: ThemeEffectContext[] = [];
  const runtime = createThemeEffectsRuntime(async () => ({
    mount: (_host: unknown, given: ThemeEffectContext) => {
      seen.push(given);
      return instance;
    },
  }));
  await runtime.start(descriptor, context);
  return { runtime, seen };
}

describe("the state in the context of a theme's effect", () => {
  beforeEach(() => {
    vi.stubGlobal("document", { querySelectorAll: () => [] });
    vi.stubGlobal("window", globalThis);
  });
  afterEach(() => vi.unstubAllGlobals());

  it("gives the screen and the customer's state to mount", async () => {
    const { seen } = await running({ update() {}, dispose() {} });
    expect(seen).toEqual([context]);
  });

  it("watches the state only for a module that asked", async () => {
    const plain = await running({ update() {}, dispose() {} });
    expect(plain.runtime.watchesState).toBe(false);
    const asked = await running({ update() {}, dispose() {}, watchState: true });
    expect(asked.runtime.watchesState).toBe(true);
    await asked.runtime.dispose();
    expect(asked.runtime.watchesState).toBe(false);
  });

  it("tells a failed update from a finished one", async () => {
    const update = vi.fn().mockResolvedValueOnce(undefined).mockRejectedValueOnce(new Error("x"));
    const { runtime } = await running({ update, dispose() {}, watchState: true });
    await runtime.update({ ...context, screen: "devices" });
    expect(update).toHaveBeenCalledWith({ ...context, screen: "devices" });
    await expect(runtime.update(context)).rejects.toThrow("x");
  });
});
