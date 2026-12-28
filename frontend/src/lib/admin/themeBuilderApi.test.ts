import { describe, expect, it } from "vitest";
import { createBuilderThemeAfresh, saveBuilderTheme } from "./themeBuilderApi";
import type { AdminApi } from "./checkoutLayoutsApi";

/** A server whose library is at `generation`; another tab moves it before the first call. */
function server(conflicts: number) {
  const sent: number[] = [];
  let generation = 5;
  let left = conflicts;
  const api = (async (_path: string, init?: { body?: string }) => {
    const expected = JSON.parse(String(init?.body || "{}")).expected_generation;
    sent.push(expected);
    if (left > 0) {
      left -= 1;
      generation += 1;
      return { ok: false, error: "catalog_changed" };
    }
    if (expected !== generation) return { ok: false, error: "catalog_changed" };
    generation += 1;
    return { ok: true, keys: ["mine"], generation };
  }) as unknown as AdminApi;
  const library = {
    generation: 5,
    refreshed: 0,
    async refresh() {
      this.refreshed += 1;
      this.generation = generation;
    },
  };
  return { api, library, sent };
}

describe("creating a theme after the library changed", () => {
  it("reads the library again and tries once more", async () => {
    const { api, library, sent } = server(1);
    const created = await createBuilderThemeAfresh(api, "dark", "Mine", library);
    expect(created).toEqual({ key: "mine", generation: 7 });
    expect(sent).toEqual([5, 6]);
    expect(library.refreshed).toBe(1);
  });

  it("does not try a third time, and the next attempt starts from the fresh library", async () => {
    const { api, library, sent } = server(2);
    await expect(createBuilderThemeAfresh(api, "dark", "Mine", library)).rejects.toMatchObject({
      error: "catalog_changed",
    });
    expect(sent).toEqual([5, 6]);
    expect(library.generation).toBe(6);
    await expect(createBuilderThemeAfresh(api, "dark", "Mine", library)).resolves.toMatchObject({
      key: "mine",
    });
  });

  it("keeps a copy a copy on the second try", async () => {
    const { api, library } = server(1);
    const bodies: unknown[] = [];
    const watched = (async (path: string, init?: { body?: string }) => {
      bodies.push(JSON.parse(String(init?.body)));
      return api(path as never, init as never);
    }) as unknown as AdminApi;
    await createBuilderThemeAfresh(watched, null, "Copy", library, "aurora");
    expect(bodies).toEqual([
      { copy_of: "aurora", name: "Copy", expected_generation: 5 },
      { copy_of: "aurora", name: "Copy", expected_generation: 6 },
    ]);
  });

  it("passes other refusals on without reading the library", async () => {
    const api = (async () => ({
      ok: false,
      error: "theme_builder_invalid",
    })) as unknown as AdminApi;
    const library = { generation: 1, refresh: async () => expect.fail("no reload") };
    await expect(createBuilderThemeAfresh(api, "dark", "Mine", library)).rejects.toMatchObject({
      error: "theme_builder_invalid",
    });
  });
});

describe("saving a theme after the library changed", () => {
  const parts = { builder: { schema_version: 1, theme_api: 2 } as const, css: "", migrated: "" };
  const opened = { key: "night", builtin: false, digest: "one", generation: 5 };
  /** The library is at 6; `digest` is what the theme is now. */
  function shop(digest: string) {
    const sent: number[] = [];
    const api = (async (_path: string, init?: { body?: string }) => {
      if (!init) return { ok: true, key: "night", builder: {}, digest, generation: 6 };
      const expected = JSON.parse(String(init.body)).expected_generation;
      sent.push(expected);
      return expected === 6
        ? { ok: true, keys: ["night"], generation: 7 }
        : { ok: false, error: "catalog_changed" };
    }) as unknown as AdminApi;
    return { api, sent };
  }

  it("goes again when another theme was changed", async () => {
    const { api, sent } = shop("one");
    await expect(saveBuilderTheme(api, opened, parts, "Night")).resolves.toBe("night");
    expect(sent).toEqual([5, 6]);
  });

  it("does not go over a revision saved in another window", async () => {
    const { api, sent } = shop("two");
    await expect(saveBuilderTheme(api, opened, parts, "Night")).rejects.toMatchObject({
      error: "catalog_changed",
    });
    expect(sent).toEqual([5]);
  });
});
