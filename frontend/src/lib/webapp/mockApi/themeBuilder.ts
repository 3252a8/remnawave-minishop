/**
 * The theme editor's API in the documentation demo (`/api/admin/themes/builder…`, as
 * `backend/bot/app/web/admin_api_impl/theme_builder.py`): themes of the editor are
 * packages of the demo's theme library, a save is a new version of the package and
 * the library's rollback takes it back. Drafts live in memory.
 */
import { strFromU8, strToU8 } from "fflate";
import type { ThemeEntry } from "../../admin/appearanceOptions";
import type { components } from "../../api/openapi.generated";
import type { ThemeBuilder } from "../../theme/builder";
import { builderThemeEntry } from "../../theme/builderCompile";
import { forkThemeCss } from "../../theme/builderPackage";
import type { DemoPackage } from "./themePackages";
import { demoAssetUrls } from "./themePreview";
import MOVES from "./themeMigration.generated.json";
import CSS_CHECK from "./themeCssCheck.generated.json";

type BuilderThemeOut = components["schemas"]["BuilderThemeOut"];
type BuilderSaved = components["schemas"]["BuilderSaved"];

/** What the editor needs of the demo's theme library. */
export type DemoThemeStore = {
  generation(): number;
  /** Counts a change and returns the new generation. */
  changed(): number;
  get(key: string): DemoPackage | undefined;
  history(key: string): DemoPackage[];
  /** Puts a version in place; the one it replaces goes to the history. */
  put(key: string, item: DemoPackage): void;
  themes(): ThemeEntry[];
  save(themes: ThemeEntry[]): void;
  builtin(key: string): boolean;
};

const drafts = new Map<string, BuilderSaved>();
const STYLE_FILE = "style.css";
// The sheet of a theme of the older format moved into the editor (served in core.base).
const MIGRATED_FILE = "migrated.css";

function body(options: RequestInit): Record<string, unknown> {
  try {
    const value: unknown = JSON.parse(String(options.body || "{}"));
    return value && typeof value === "object" ? (value as Record<string, unknown>) : {};
  } catch {
    throw { error: "invalid_payload" };
  }
}

function invalid(path: string): never {
  throw { error: "theme_builder_invalid", errors: { path }, message: "invalid value" };
}

/** The check is the server's: the demo knows its answer to one sheet (its own example). */
function cssCheck(css: string): { ok: true } & components["schemas"]["CssCheckOut"] {
  if (css.trim() !== CSS_CHECK.css.trim()) throw { error: "theme_check_unavailable" };
  return { ok: true, ...(CSS_CHECK.answer as components["schemas"]["CssCheckOut"]) };
}

function settings(value: unknown): ThemeBuilder {
  const builder = (value && typeof value === "object" ? value : {}) as ThemeBuilder;
  return { ...builder, schema_version: 1, theme_api: 2, name: (builder.name || "").trim() };
}

// The Cyrillic letters from U+0430 on in Latin, as the server writes them (keys.py).
const LATIN = "a b v g d e zh z i y k l m n o p r s t u f kh ts ch sh shch  y  e yu ya".split(" ");
const LATIN_MORE: Record<number, string> = {
  0x451: "e",
  0x454: "ye",
  0x456: "i",
  0x457: "yi",
  0x491: "g",
  0x45e: "u",
};

function transliterated(name: string): string {
  return [...name.toLowerCase()]
    .map((letter) => {
      const code = letter.codePointAt(0) || 0;
      return LATIN_MORE[code] ?? LATIN[code - 0x430] ?? letter;
    })
    .join("");
}

function slug(name: string): string {
  return transliterated(name)
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^[-_]+|[-_]+$/g, "")
    .slice(0, 64);
}

function freeKey(store: DemoThemeStore, candidates: string[]): string {
  const used = (key: string) =>
    store.builtin(key) || store.themes().some((theme) => theme.key === key);
  const stem = candidates.map(slug).find(Boolean) || "theme";
  if (!used(stem)) return stem;
  for (let number = 2; ; number++) {
    const key = `${stem.slice(0, 64 - String(number).length - 1)}-${number}`;
    if (!used(key)) return key;
  }
}

function builderOf(item: DemoPackage | undefined): ThemeBuilder | null {
  const file = item?.files["builder.json"];
  if (!file || item?.source?.kind !== "builder") return null;
  return JSON.parse(strFromU8(file)) as ThemeBuilder;
}

function revision(
  store: DemoThemeStore,
  key: string,
  builder: ThemeBuilder,
  css: string,
  version: string,
  migrated = "",
  /** The package the theme was copied from: its author and licence stay. */
  origin?: components["schemas"]["PackageMetadata"]
): DemoPackage {
  const sheet = Boolean(css.trim());
  const moved = Boolean(migrated.trim());
  const { custom_css: _css, migrated_css: _moved, ...said } = builder;
  // As the server writes builder.json: a sheet the theme does not have is not named.
  const settled = {
    ...said,
    ...(sheet ? { custom_css: true } : {}),
    ...(moved ? { migrated_css: true } : {}),
  } as ThemeBuilder;
  const base = store.themes().find((theme) => theme.key === (builder.based_on || "dark"));
  const theme = builderThemeEntry(key, settled, base) as ThemeEntry;
  const kept: Record<string, string> = origin?.description || {};
  const own = builder.description || "";
  const metadata: components["schemas"]["PackageMetadata"] = {
    author: null,
    license: "",
    homepage: "",
    preview: "",
    effects: null,
    ...structuredClone(origin),
    schema_version: 2,
    version,
    description: own && !Object.values(kept).includes(own) ? { ru: own, en: own } : kept,
    compatibility: { theme_api: 2 },
  };
  const files: Record<string, Uint8Array> = {
    "theme.json": strToU8(JSON.stringify(theme, null, 2)),
    "builder.json": strToU8(JSON.stringify(settled, null, 2)),
    "theme-package.json": strToU8(JSON.stringify(metadata, null, 2)),
  };
  if (sheet) files[STYLE_FILE] = strToU8(css);
  if (moved) files[MIGRATED_FILE] = strToU8(migrated);
  return {
    theme,
    files,
    metadata,
    source: {
      kind: "builder",
      label: "",
      url: "",
      ref: "",
      commit: "",
      subdir: "",
      copied_from: "",
      migrated_from: "",
      migration: null,
    },
  };
}

/** What the editor does not write itself: it goes along from revision to revision. */
function assetsOf(item: DemoPackage, effects = true): Record<string, Uint8Array> {
  const written = ["theme.json", "theme-package.json", "builder.json", STYLE_FILE, MIGRATED_FILE];
  const script = effects ? item.metadata.effects : null;
  const declared = script ? [script.entry, ...(script.styles || [])] : [];
  return Object.fromEntries(
    Object.entries(item.files).filter(
      ([path]) =>
        !written.includes(path) &&
        !/^[._]/.test(path) &&
        (declared.includes(path) || !/\.(?:css|js)$/i.test(path))
    )
  );
}

/**
 * A copy of an installed theme with the editor's settings, as the server makes it: its
 * settings, its CSS under the copy's key, its files and its author; the original is not
 * changed, and its JavaScript waits for a consent of its own.
 */
function copied(store: DemoThemeStore, key: string, original: string, name: string): DemoPackage {
  const source = store.get(original);
  const file = source?.files["builder.json"];
  if (!source || !file) throw { error: "theme_not_editable", detail: original };
  const builder = { ...(JSON.parse(strFromU8(file)) as ThemeBuilder), name };
  const read = (path: string) =>
    path && source.files[path]
      ? forkThemeCss(strFromU8(source.files[path]), original, key, path)
      : "";
  const css = read(String(source.theme.css_file || "") || (builder.custom_css ? STYLE_FILE : ""));
  const migrated = builder.migrated_css ? read(MIGRATED_FILE) : "";
  const version = source.metadata.version || "1.0.0";
  const item = revision(store, key, builder, css, version, migrated, source.metadata);
  item.files = { ...assetsOf(source), ...item.files };
  item.source = { ...item.source!, copied_from: original };
  return item;
}

function same(left: DemoPackage, right: DemoPackage): boolean {
  const names = Object.keys(left.files).filter((name) => name !== "theme-package.json");
  return (
    names.length === Object.keys(right.files).length - 1 &&
    names.every((name) => strFromU8(left.files[name]) === strFromU8(right.files[name] || []))
  );
}

function nextVersion(item: DemoPackage | undefined): string {
  const major = Number((item?.metadata.version || "").split(".")[0]);
  return `${Number.isInteger(major) && major > 0 ? major + 1 : 1}.0.0`;
}

function show(store: DemoThemeStore, key: string, item: DemoPackage): void {
  const themes = store.themes();
  const at = themes.findIndex((theme) => theme.key === key);
  const kept = at >= 0 ? themes[at] : undefined;
  const entry = { ...item.theme, enabled: kept?.enabled ?? true };
  if (at >= 0) themes[at] = entry;
  else themes.push(entry);
  store.save(themes);
}

function opened(
  store: DemoThemeStore,
  key: string
): BuilderThemeOut & { asset_urls?: Record<string, string> } {
  const draft = drafts.get(key) || null;
  if (store.builtin(key) && key !== "light") {
    return {
      key,
      builtin: true,
      builder: { schema_version: 1, theme_api: 2, based_on: key as "dark" } as never,
      custom_css: "",
      migrated_css: "",
      package_description: {},
      migrated_from: "",
      migration: null,
      generation: store.generation(),
      digest: "",
      revisions: [],
      draft,
    };
  }
  const item = store.get(key);
  const builder = builderOf(item);
  if (!item) throw { error: "theme_not_found" };
  if (!builder) throw { error: "theme_not_editable" };
  const versions = [item, ...store.history(key)].filter((entry) => builderOf(entry));
  return {
    key,
    builtin: false,
    builder: builder as never,
    custom_css: item.files[STYLE_FILE] ? strFromU8(item.files[STYLE_FILE]) : "",
    migrated_css: item.files[MIGRATED_FILE] ? strFromU8(item.files[MIGRATED_FILE]) : "",
    package_description: item.metadata.description || {},
    migrated_from: item.source?.migrated_from || "",
    migration: item.source?.migration ?? null,
    generation: store.generation(),
    digest: item.metadata.version,
    revisions: versions.map((entry) => ({
      digest: entry.metadata.version,
      version: entry.metadata.version,
      saved_at: 0,
    })),
    draft,
    asset_urls: demoAssetUrls(item),
  };
}

type Move = { name: string; builder: unknown; migrated_css: string; report: unknown };
const MOVED = MOVES as Record<string, Move>;

/**
 * «Move into the editor» as the server does it (migrate.py), from the moves of the demo's
 * themes of the older format written by `scripts/export_theme_migration_demo.py`.
 */
function migration(
  store: DemoThemeStore,
  parts: string[],
  method: string,
  options: RequestInit
): Record<string, unknown> | undefined {
  if (parts[0] === "migration" && method === "GET") {
    const move = MOVED[parts[1]];
    if (!move) throw { error: store.get(parts[1]) ? "theme_already_editable" : "theme_not_found" };
    return { ok: true, name: move.name, report: move.report };
  }
  if (parts[0] === "migrate" && method === "POST") {
    const request = body(options);
    const source = String(request.source || "");
    const move = MOVED[source];
    const original = store.get(source);
    if (!move || !original) throw { error: "theme_not_found" };
    if (request.expected_generation !== store.generation()) throw { error: "catalog_changed" };
    const name = String(request.name || "").trim() || move.name;
    const fresh = freeKey(store, [name, `${source}-builder`]);
    const css = forkThemeCss(move.migrated_css, source, fresh, MIGRATED_FILE);
    const builder = settings({ ...(move.builder as object), name });
    const origin = { ...original.metadata, effects: null };
    const item = revision(store, fresh, builder, "", "1.0.0", css, origin);
    item.files = { ...assetsOf(original, false), ...item.files };
    item.source = { ...item.source!, migrated_from: source, migration: move.report as never };
    store.put(fresh, item);
    show(store, fresh, item);
    return { ok: true, generation: store.changed(), keys: [fresh] };
  }
  if (parts[1] === "adopt" && method === "POST") {
    // The media library of the demo: the file itself as a data address.
    const path = String(body(options).path || "");
    const file = store.get(parts[0])?.files[path];
    if (!file) throw { error: "theme_file_not_found" };
    const type = /\.woff2$/i.test(path)
      ? "font/woff2"
      : /\.svg$/i.test(path)
        ? "image/svg+xml"
        : `image/${path.split(".").pop()}`;
    let binary = "";
    for (let offset = 0; offset < file.length; offset += 8192)
      binary += String.fromCharCode(...file.subarray(offset, offset + 8192));
    return { ok: true, url: `data:${type};base64,${btoa(binary)}` };
  }
  return undefined;
}

/** Answers `/admin/themes/builder…`; undefined for another address. */
/** The themes that name a picture: their versions shown now, their drafts and older versions. */
export function demoThemePictureUses(store: DemoThemeStore, url: string) {
  const decoder = new TextDecoder();
  const names = (item: DemoPackage | undefined) =>
    (item?.theme.names || {}) as Record<string, string>;
  const shows = (item: DemoPackage) =>
    JSON.stringify(item.theme).includes(url) ||
    Object.values(item.files).some((file) => decoder.decode(file).includes(url));
  const uses: {
    key: string;
    name: Record<string, string>;
    place: "current" | "draft" | "revision";
  }[] = [];
  for (const theme of store.themes()) {
    const current = store.get(theme.key);
    if (current && shows(current))
      uses.push({ key: theme.key, name: names(current), place: "current" });
    if (store.history(theme.key).some(shows))
      uses.push({ key: theme.key, name: names(current), place: "revision" });
  }
  const draftNames = (key: string, draft: BuilderSaved) => {
    const own = names(store.get(key));
    const name = draft.builder.name;
    return Object.keys(own).length || !name ? own : { ru: name, en: name };
  };
  for (const [key, draft] of drafts)
    if (JSON.stringify(draft).includes(url))
      uses.push({ key, name: draftNames(key, draft), place: "draft" });
  return uses;
}

export function themeBuilderResponse(
  path: string,
  options: RequestInit,
  store: DemoThemeStore
): Promise<unknown> | undefined {
  const url = new URL(path, "https://demo.invalid");
  const parts = url.pathname.split("/").slice(4);
  if (!url.pathname.startsWith("/admin/themes/builder")) return undefined;
  const method = options.method || "GET";
  return Promise.resolve()
    .then(() => {
      const [key, tail] = parts;
      const moved = migration(store, parts, method, options);
      if (moved) return moved;
      if (!key && method === "POST") {
        const request = body(options);
        if (request.expected_generation !== store.generation()) throw { error: "catalog_changed" };
        const name = String(request.name || "").trim();
        const basedOn = String(request.based_on || "");
        if (!name) invalid("name");
        const copyOf = String(request.copy_of || "");
        const draft = request.draft as { builder: object; custom_css?: string } | undefined;
        const fresh = freeKey(store, [name, `${copyOf || basedOn}-copy`]);
        const item = copyOf
          ? copied(store, fresh, copyOf, name)
          : revision(
              store,
              fresh,
              settings({ ...draft?.builder, based_on: basedOn, name }),
              String(draft?.custom_css || ""),
              "1.0.0"
            );
        if (draft) drafts.delete(basedOn);
        // What the library's menu set for the original is the copy's too.
        const { active_variant, use_in_admin } =
          store.themes().find((theme) => theme.key === copyOf) || item.theme;
        store.put(fresh, item);
        show(store, fresh, { ...item, theme: { ...item.theme, active_variant, use_in_admin } });
        return { ok: true, generation: store.changed(), keys: [fresh] };
      }
      if (!key) throw { error: "not_found" };
      if (tail === "draft") {
        if (method === "DELETE") {
          drafts.delete(key);
          return { ok: true, key };
        }
        const request = body(options);
        const saved: BuilderSaved = {
          builder: settings(request.builder) as never,
          custom_css: String(request.custom_css || ""),
          migrated_css: String(request.migrated_css || ""),
          saved_at: Date.now() / 1000,
        };
        drafts.set(key, saved);
        return { ok: true, ...saved };
      }
      if (tail === "css-check") return cssCheck(String(body(options).css || ""));
      if (method === "GET") return { ok: true, ...opened(store, key) };
      const request = body(options);
      const builder = settings(request.builder);
      if (store.builtin(key)) throw { error: "protected_theme" };
      if (request.expected_generation !== store.generation()) throw { error: "catalog_changed" };
      const previous = store.get(key);
      if (!previous) throw { error: "theme_not_found" };
      if (!builderOf(previous)) throw { error: "theme_not_editable" };
      const css = String(request.custom_css || "");
      const migrated = String(request.migrated_css || "");
      // The files and the author of a copied package, and where it came from, go along.
      const origin = { ...previous.metadata, ...(builder.description ? {} : { description: {} }) };
      const carried = (version: string) => {
        const next = revision(store, key, builder, css, version, migrated, origin);
        next.files = { ...assetsOf(previous), ...next.files };
        next.source = previous.source;
        return next;
      };
      const unchanged = carried(previous.metadata.version);
      drafts.delete(key);
      if (same(unchanged, previous))
        return { ok: true, generation: store.generation(), keys: [key] };
      const item = carried(nextVersion(previous));
      store.put(key, item);
      show(store, key, item);
      return { ok: true, generation: store.changed(), keys: [key] };
    })
    .catch((error: unknown) => ({ ok: false, ...(error as Record<string, unknown>) }));
}
