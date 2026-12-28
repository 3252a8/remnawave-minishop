import { describe, expect, it, vi } from "vitest";

import { createThemesStore } from "./themesStore.svelte";

function makeStore(api = vi.fn()) {
  const store = createThemesStore({
    api,
    flash: vi.fn(),
    at: (key: string) => key,
  });
  return { api, store };
}

describe("themesStore", () => {
  it("persists the explicitly activated theme", async () => {
    const api = vi.fn().mockResolvedValue({
      ok: true,
      generation: 2,
      catalog: {
        default_theme: "ocean",
        themes: [
          { key: "dark", tokens: { color_scheme: "dark" } },
          { key: "ocean", tokens: { color_scheme: "light" } },
        ],
      },
    });
    const { store } = makeStore(api);
    store.themesCatalog = {
      default_theme: "dark",
      themes: [
        { key: "dark", tokens: { color_scheme: "dark" } },
        { key: "ocean", tokens: { color_scheme: "light" } },
      ],
    };
    store.savedThemesCatalog = structuredClone(store.themesCatalog);

    store.setCurrentTheme("ocean");

    await expect(store.saveThemes()).resolves.toBe(true);
    expect(JSON.parse(api.mock.calls[0][1].body)).toMatchObject({
      catalog: { default_theme: "ocean" },
    });
    expect(store.savedThemesCatalog.default_theme).toBe("ocean");
  });

  it.each([
    ["a lost connection", () => Promise.reject(new TypeError("Failed to fetch"))],
    ["a refusal", () => Promise.resolve({ ok: false, error: "themes_busy" })],
  ])("leaves no unsaved activation behind after %s", async (_name, refuse) => {
    const catalog = {
      default_theme: "dark",
      themes: [{ key: "dark" }, { key: "ocean" }],
    };
    let failing = true;
    const api = vi.fn().mockImplementation((_path, options) => {
      if (options?.method === "PUT" && failing) return refuse();
      const sent = options?.method === "PUT" ? JSON.parse(options.body).catalog : catalog;
      return Promise.resolve({ ok: true, generation: 1, catalog: sent });
    });
    const flash = vi.fn();
    const store = createThemesStore({ api, flash, at: (key: string) => key });
    await store.loadThemes();
    store.setCurrentTheme("ocean");
    await expect(store.saveThemes()).resolves.toBe(false);
    expect(flash).toHaveBeenCalledOnce();

    failing = false;
    store.toggleAdminUse("dark", false);
    await expect(store.saveThemes()).resolves.toBe(true);
    expect(store.savedThemesCatalog.default_theme).toBe("dark");
  });

  it("says that a logo was not uploaded when the connection is lost", async () => {
    const flash = vi.fn();
    const api = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    const store = createThemesStore({ api, flash, at: (key: string) => key });
    await expect(store.uploadLogoFile(new File(["x"], "logo.png"))).resolves.toBeNull();
    await expect(store.uploadFaviconUrl("https://a.example/i.png")).resolves.toBeNull();
    expect(flash).toHaveBeenCalledTimes(2);
    expect(store.themesSaving).toBe(false);
  });

  it("keeps an explicit 100% logo override when a package uses another default", async () => {
    const initialCatalog = {
      default_theme: "ocean",
      themes: [
        {
          key: "ocean",
          tokens: { home_logo_scale_desktop: 125 },
          variants: { dark: { home_logo_scale_desktop: 100 } },
        },
      ],
    };
    const api = vi.fn().mockImplementation((_path, options) => {
      const catalog = options?.method === "PUT" ? JSON.parse(options.body).catalog : initialCatalog;
      return Promise.resolve({ ok: true, generation: 2, catalog });
    });
    const { store } = makeStore(api);
    await store.loadThemes();

    store.setCurrentTheme("ocean");
    await store.saveThemes();

    const payload = JSON.parse(api.mock.calls[1][1].body);
    expect(payload.catalog.themes[0].variants.dark.home_logo_scale_desktop).toBe(100);
  });

  it("refreshes the runtime after a theme-library mutation", async () => {
    const onThemesSaved = vi.fn();
    const api = vi.fn().mockResolvedValue({
      ok: true,
      generation: 3,
      catalog: { default_theme: "dark", themes: [] },
    });
    const store = createThemesStore({
      api,
      flash: vi.fn(),
      at: (key: string) => key,
      onThemesSaved,
    });

    await store.library.refresh();

    expect(onThemesSaved).toHaveBeenCalledOnce();
    expect(api).toHaveBeenCalledWith("/admin/themes");
  });

  it("surfaces whether uploaded appearance assets were persisted", async () => {
    const api = vi.fn().mockResolvedValue({
      ok: true,
      logo_url: "/webapp-uploaded-logo/logo.png",
      favicon_url: "/webapp-favicon/logo/icon-180.png",
      persisted: false,
    });
    const { store } = makeStore(api);

    const result = await store.uploadLogoUrl("https://example.com/logo.png");

    expect(api).toHaveBeenCalledWith("/admin/appearance/logo", {
      method: "POST",
      body: JSON.stringify({ url: "https://example.com/logo.png" }),
    });
    expect(result).toEqual({
      logoUrl: "/webapp-uploaded-logo/logo.png",
      faviconUrl: "/webapp-favicon/logo/icon-180.png",
      persisted: false,
    });
  });

  it("returns favicon upload persistence state", async () => {
    const api = vi.fn().mockResolvedValue({
      ok: true,
      favicon_url: "/webapp-favicon/custom/icon-180.png",
      persisted: true,
    });
    const { store } = makeStore(api);

    const result = await store.uploadFaviconUrl("https://example.com/icon.png");

    expect(api).toHaveBeenCalledWith("/admin/appearance/favicon", {
      method: "POST",
      body: JSON.stringify({ url: "https://example.com/icon.png" }),
    });
    expect(result).toEqual({
      faviconUrl: "/webapp-favicon/custom/icon-180.png",
      persisted: true,
    });
  });

  it("uploads a captured preview as multipart data and refreshes the library", async () => {
    const api = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        preview_url: "/webapp-theme-assets/ocean/previews/desktop.webp?v=2",
      })
      .mockResolvedValueOnce({ ok: true, generation: 2, writable: true, installations: [] });
    const { store } = makeStore(api);

    await expect(store.library.uploadPreview("ocean", new Blob(["image"]))).resolves.toContain(
      "/previews/desktop.webp"
    );
    expect(api.mock.calls[0][0]).toBe("/admin/themes/library/ocean/preview");
    expect(api.mock.calls[0][1].body).toBeInstanceOf(FormData);
  });

  it("activates a theme right after the picture of a card was uploaded", async () => {
    // A picture is a change of the library: the server moves its generation.
    let generation = 1;
    const catalog = { default_theme: "dark", themes: [{ key: "dark" }, { key: "ocean" }] };
    const api = vi.fn().mockImplementation((path: string, options?: RequestInit) => {
      if (path.endsWith("/preview")) {
        generation += 1;
        return Promise.resolve({ ok: true, preview_url: "/previews/desktop.webp" });
      }
      if (options?.method !== "PUT")
        return Promise.resolve({ ok: true, generation, catalog, installations: [] });
      const sent = JSON.parse(String(options.body));
      if (sent.expected_generation !== generation)
        return Promise.resolve({ ok: false, error: "catalog_changed" });
      generation += 1;
      return Promise.resolve({ ok: true, generation, catalog: sent.catalog });
    });
    const { store } = makeStore(api);
    await store.loadThemes();
    await store.library.uploadPreview("ocean", new Blob(["image"]));
    store.setCurrentTheme("ocean");
    await expect(store.saveThemes()).resolves.toBe(true);
    expect(store.savedThemesCatalog.default_theme).toBe("ocean");
  });
});
