import { strFromU8, strToU8, unzipSync, zipSync } from "fflate";
import { describe, expect, it } from "vitest";

describe("the theme editor in the documentation demo", () => {
  it("creates, keeps a draft, saves and rolls back a theme", async () => {
    const { themePackageResponse } = await import("./themePackages");
    const { DEV_MOCK } = await import("../previewMock");
    const ask = (path: string, init: RequestInit = {}) =>
      themePackageResponse(path, init) as Promise<Record<string, unknown>>;
    DEV_MOCK.config.themesCatalog = {
      default_theme: "dark",
      themes: [{ key: "dark", names: { ru: "По умолчанию" }, tokens: { bg: "#000" } }],
    } as never;
    const library = (await ask("/admin/themes/library")) as { generation: number };

    const base = await ask("/admin/themes/builder/windows95");
    expect(base).toMatchObject({ ok: true, builtin: true, builder: { based_on: "windows95" } });

    const created = await ask("/admin/themes/builder", {
      method: "POST",
      body: JSON.stringify({
        based_on: "dark",
        name: "Night",
        expected_generation: library.generation,
      }),
    });
    expect(created).toMatchObject({ ok: true, keys: ["night"] });
    expect(DEV_MOCK.config.themesCatalog?.themes.map((theme) => theme.key)).toContain("night");

    await ask("/admin/themes/builder/night/draft", {
      method: "PUT",
      body: JSON.stringify({ builder: { style: { spacing: { inner: 3 } } } }),
    });
    const opened = await ask("/admin/themes/builder/night");
    expect(opened).toMatchObject({ draft: { builder: { style: { spacing: { inner: 3 } } } } });

    const saved = await ask("/admin/themes/builder/night", {
      method: "PUT",
      body: JSON.stringify({
        builder: { based_on: "dark", name: "Night", style: { spacing: { inner: 3 } } },
        custom_css: "",
        expected_generation: opened.generation,
      }),
    });
    expect(saved).toMatchObject({ ok: true });
    const after = await ask("/admin/themes/builder/night");
    expect(after).toMatchObject({ draft: null, revisions: [{ version: "2.0.0" }, {}] });
    const shown = DEV_MOCK.config.themesCatalog?.themes.find((theme) => theme.key === "night");
    expect(shown?.looks).toMatchObject({ density: "compact" });

    const back = await ask("/admin/themes/library/night/rollback", {
      method: "POST",
      body: JSON.stringify({ expected_generation: after.generation }),
    });
    expect(back).toMatchObject({ ok: true });
    const rolled = await ask("/admin/themes/builder/night");
    expect(rolled).toMatchObject({ revisions: [{ version: "1.0.0" }, { version: "2.0.0" }] });
  });

  it("takes in the theme's own ZIP and warns of one without its settings", async () => {
    const { themePackageResponse } = await import("./themePackages");
    const { DEV_MOCK } = await import("../previewMock");
    const ask = (path: string, init: RequestInit = {}) =>
      themePackageResponse(path, init) as Promise<Record<string, unknown>>;
    DEV_MOCK.config.themesCatalog = {
      default_theme: "dark",
      themes: [{ key: "dark", names: { ru: "По умолчанию" }, tokens: { bg: "#000" } }],
    } as never;
    const generation = async () => (await ask("/admin/themes/library")).generation;
    const body = async (value: object) =>
      JSON.stringify({ ...value, expected_generation: await generation() });
    await ask("/admin/themes/builder", {
      method: "POST",
      body: await body({ based_on: "dark", name: "Own zip" }),
    });
    const load = async (files: Record<string, Uint8Array>) => {
      const form = new FormData();
      form.append("file", new File([new Uint8Array(zipSync(files))], "own.zip"));
      const answer = await ask("/admin/themes/imports", { method: "POST", body: form });
      return answer.operation as { id: string; candidates: { key: string; warnings: string[] }[] };
    };
    const theme = strToU8('{"key":"own-zip","names":{"ru":"Own"}}');
    const settings = strToU8(
      '{"based_on":"dark","name":"Changed","style":{"spacing":{"inner":3}}}'
    );

    const bare = await load({ "own-zip/theme.json": theme });
    expect(bare.candidates).toMatchObject([
      { key: "own-zip", warnings: ["editor_theme_replaced"] },
    ]);
    const own = await load({ "own-zip/theme.json": theme, "own-zip/builder.json": settings });
    expect(own.candidates).toMatchObject([{ key: "own-zip", warnings: [] }]);
    const installed = await ask(`/admin/themes/imports/${own.id}/install`, {
      method: "POST",
      body: await body({
        choices: [{ key: "own-zip", action: "update" }],
        idempotency_key: "own-zip-0000000001",
      }),
    });
    expect(installed).toMatchObject({ ok: true });
    const opened = await ask("/admin/themes/builder/own-zip");
    expect(opened).toMatchObject({ ok: true, builder: { name: "Changed" } });
    const shown = DEV_MOCK.config.themesCatalog?.themes.find((item) => item.key === "own-zip");
    expect(shown?.looks).toMatchObject({ density: "compact" });
  });

  it("keeps the owner's colours over an installed theme and gives the author's back", async () => {
    const { themePackageResponse } = await import("./themePackages");
    const { DEV_MOCK } = await import("../previewMock");
    const ask = (path: string, init: RequestInit = {}) =>
      themePackageResponse(path, init) as Promise<Record<string, unknown>>;
    DEV_MOCK.config.themesCatalog = {
      default_theme: "dark",
      themes: [{ key: "dark", names: { ru: "По умолчанию" }, tokens: { bg: "#000" } }],
    } as never;
    const theme = { key: "reef", tokens: { radius: "12px" }, variants: { dark: { bg: "#111" } } };
    const form = new FormData();
    const zip = zipSync({ "reef/theme.json": strToU8(JSON.stringify(theme)) });
    form.append("file", new File([new Uint8Array(zip)], "reef.zip"));
    const { operation } = await ask("/admin/themes/imports", { method: "POST", body: form });
    const generation = (await ask("/admin/themes/library")).generation;
    await ask(`/admin/themes/imports/${(operation as { id: string }).id}/install`, {
      method: "POST",
      body: JSON.stringify({
        choices: [{ key: "reef", action: "install" }],
        idempotency_key: "reef-0000000000001",
        expected_generation: generation,
      }),
    });
    const path = "/admin/themes/library/reef/look";
    const read = await ask(path);
    expect(read).toMatchObject({ schemes: ["dark"], own: { tokens: {}, variants: {} } });
    const put = (own: object, at: unknown) =>
      ask(path, { method: "PUT", body: JSON.stringify({ own, expected_generation: at }) });
    const own = { tokens: { radius: "0px" }, variants: { dark: { bg: "#ff0000" } } };
    const saved = await put(own, read.generation);
    expect(saved).toMatchObject({ ok: true });
    expect(await ask(path)).toMatchObject({ own, author: { tokens: { radius: "12px" } } });
    expect(await put({ tokens: {}, variants: {} }, read.generation)).toMatchObject({
      ok: false,
      error: "catalog_changed",
    });
    await put({ tokens: {}, variants: {} }, saved.generation);
    expect(await ask(path)).toMatchObject({ own: { tokens: {}, variants: {} } });
    expect(await ask("/admin/themes/library/dark/look")).toMatchObject({ ok: false });
  });

  it("copies an installed theme with everything its author put in it", async () => {
    const { themePackageResponse, readDemoZip } = await import("./themePackages");
    const { DEV_MOCK } = await import("../previewMock");
    const ask = (path: string, init: RequestInit = {}) =>
      themePackageResponse(path, init) as Promise<Record<string, unknown>>;
    DEV_MOCK.config.themesCatalog = {
      default_theme: "dark",
      themes: [
        {
          key: "dark",
          names: { ru: "По умолчанию" },
          tokens: { bg: "#000" },
          variants: { dark: { bg: "#010101" }, light: { bg: "#fff" } },
        },
      ],
    } as never;
    const json = (value: unknown) => strToU8(JSON.stringify(value));
    const files = {
      "theme.json": json({ key: "neon", names: { ru: "Neon" }, css_file: "css/neon.css" }),
      "builder.json": json({
        based_on: "dark",
        name: "Neon",
        custom_css: true,
        style: { variants: { dark: { tokens: { accent: "#ff00aa" } } } },
        screens: { cabinet: { nav: { phone: { format: "top" } } } },
      }),
      "theme-package.json": json({
        schema_version: 2,
        version: "2.3.0",
        license: "OFL-1.1",
        author: { name: "Author" },
        compatibility: { theme_api: 2 },
        effects: { api_version: 1, entry: "effects/main.js", targets: ["shell.background"] },
      }),
      "css/neon.css": strToU8(".theme-key-neon p { background: url(../img/dot.png); }"),
      "effects/main.js": strToU8("export const mount = () => {};"),
      "img/dot.png": new Uint8Array([1]),
      "fonts/LICENSE.md": strToU8("OFL"),
    };
    const zip = (all: Record<string, Uint8Array>) =>
      zipSync(
        Object.fromEntries(Object.entries(all).map(([name, data]) => ["neon/" + name, data]))
      );
    // A short theme.json is drawn with the settings: the preview and the cabinet show them.
    const [read] = readDemoZip(zip(files));
    expect(read.theme).toMatchObject({
      looks: { nav: "top" },
      variants: { dark: { bg: "#010101", accent: "#ff00aa" }, light: { bg: "#fff" } },
    });
    const nameless = { ...files, "theme.json": json({ key: "neon" }) };
    expect(() => readDemoZip(zip(nameless))).toThrowError(
      expect.objectContaining({ error: "custom_css_without_file" })
    );

    const body = new FormData();
    body.append("file", new File([new Uint8Array(zip(files))], "neon.zip"));
    const imported = (await ask("/admin/themes/imports", { method: "POST", body })) as {
      operation: { id: string; generation: number };
    };
    const { id } = imported.operation;
    const generation = async () => (await ask("/admin/themes/library")).generation;
    await ask(`/admin/themes/imports/${id}/install`, {
      method: "POST",
      body: JSON.stringify({
        choices: [{ key: "neon", action: "install", effects: "allow" }],
        expected_generation: await generation(),
        idempotency_key: "copy-of-neon-0001",
      }),
    });
    // «Open in …» of the library's menu: the copy opens there too.
    const shown = (key: string) =>
      DEV_MOCK.config.themesCatalog!.themes!.find((theme) => theme.key === key)!;
    shown("neon").active_variant = "light";
    const created = await ask("/admin/themes/builder", {
      method: "POST",
      body: JSON.stringify({
        copy_of: "neon",
        name: "Вечерний тариф",
        expected_generation: await generation(),
      }),
    });
    expect(created).toMatchObject({ ok: true, keys: ["vecherniy-tarif"] });
    expect(shown("vecherniy-tarif").active_variant).toBe("light");
    expect(await ask("/admin/themes/builder/vecherniy-tarif")).toMatchObject({
      custom_css: '.theme-key-vecherniy-tarif p { background: url("img/dot.png"); }',
    });
    const library = (await ask("/admin/themes/library")) as {
      installations: { key: string; version: string; effects_enabled: boolean }[];
    };
    const of = (key: string) => library.installations.find((item) => item.key === key);
    expect(of("neon")).toMatchObject({ effects_enabled: true });
    expect(of("vecherniy-tarif")).toMatchObject({ version: "2.3.0", effects_enabled: false });

    const exported = (await ask("/admin/themes/export", {
      method: "POST",
      body: JSON.stringify({ keys: ["vecherniy-tarif"] }),
    })) as unknown as Blob;
    const out = unzipSync(new Uint8Array(await exported.arrayBuffer()));
    const names = Object.keys(out).map((name) => name.replace("vecherniy-tarif/", ""));
    expect(names).toEqual(
      expect.arrayContaining(["style.css", "effects/main.js", "img/dot.png", "fonts/LICENSE.md"])
    );
    expect(names).not.toContain("css/neon.css");
    expect(JSON.parse(strFromU8(out["vecherniy-tarif/theme.json"]))).toEqual({
      key: "vecherniy-tarif",
      names: { ru: "Вечерний тариф", en: "Вечерний тариф" },
      css_file: "style.css",
    });
    expect(JSON.parse(strFromU8(out["vecherniy-tarif/theme-package.json"]))).toMatchObject({
      author: { name: "Author" },
      license: "OFL-1.1",
    });
  });
});
