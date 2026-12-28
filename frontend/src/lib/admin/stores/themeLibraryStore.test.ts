import { afterEach, describe, expect, it, vi } from "vitest";

import { createThemeLibraryStore } from "./themeLibraryStore.svelte.js";

afterEach(() => {
  vi.useRealTimers();
});

describe("themeLibraryStore", () => {
  it("retains the import failure code and detail after polling", async () => {
    vi.useFakeTimers();
    const api = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        operation: {
          id: "import-1",
          state: "validating",
          candidates: [],
          error: "",
          detail: "",
        },
      })
      .mockResolvedValueOnce({
        ok: true,
        operation: {
          id: "import-1",
          state: "failed",
          candidates: [],
          error: "missing_css_file",
          detail: "ocean/style.css",
        },
      });
    const store = createThemeLibraryStore({
      api,
      onChanged: vi.fn(),
      at: (_key, _params, fallback = "") => fallback,
      flash: vi.fn(),
    });

    const inspection = store.inspect({
      url: "https://gitlab.com/example/themes",
      ref: "main",
      subdir: "themes",
    });
    await vi.advanceTimersByTimeAsync(1500);
    await inspection;

    expect(store.failure).toEqual({
      code: "missing_css_file",
      detail: "ocean/style.css",
    });
    expect(store.error).toContain("ocean/style.css");
  });

  it.each([
    ["1.0.0", true],
    ["2.0.0", false],
  ])("takes a version back after another change of the library: %s, %s", async (version, done) => {
    // The library is at 2 already; the theme itself is as it was, or not.
    let generation = 1;
    let now = "1.0.0";
    const api = vi.fn().mockImplementation((_path: string, options?: RequestInit) => {
      if (options?.method !== "POST") {
        const installations = [{ key: "mine", digest: "", metadata: { version: now } }];
        return Promise.resolve({ ok: true, installations, generation, writable: true });
      }
      const sent = JSON.parse(String(options.body)).expected_generation;
      return Promise.resolve(sent === 2 ? { ok: true } : { ok: false, error: "catalog_changed" });
    });
    const flash = vi.fn();
    const at = (_key: string, _params?: unknown, fallback = "") => fallback;
    const store = createThemeLibraryStore({ api, onChanged: vi.fn(), at, flash });
    await store.load();
    [generation, now] = [2, version];
    await expect(store.mutate("mine", "rollback")).resolves.toBe(done);
    expect(flash).toHaveBeenCalledTimes(done ? 0 : 1);
  });

  it("lets an import go and says what it could not read when the connection is lost", async () => {
    const operation = { id: "import-1", state: "ready", candidates: [] };
    const api = vi
      .fn()
      .mockResolvedValueOnce({ ok: true, operation })
      .mockResolvedValueOnce({ ok: true, installations: [], generation: 1, writable: true })
      .mockRejectedValue(new TypeError("Failed to fetch"));
    const store = createThemeLibraryStore({
      api,
      onChanged: () => Promise.reject(new TypeError("Failed to fetch")),
      at: (key: string) => key,
      flash: vi.fn(),
    });
    await store.inspect({ url: "https://gitlab.com/example/themes", ref: "", subdir: "" });
    expect(store.operation?.state).toBe("ready");
    await store.cancel();
    expect([store.operation, store.error]).toEqual([null, ""]);
    await store.refresh();
    expect(store.error).toBe("error_network");
  });
});
