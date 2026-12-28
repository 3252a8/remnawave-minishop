/** The documentation demo keeps packages in memory and never downloads Git repositories. */
import { THEME_CASCADE_LAYERS } from "$lib/theme/layers";
import { ROLES_RULE } from "$lib/theme/roles";
import { DEMO_SHEET_PREFIX, demoSheetId, storeDemoThemeSheet } from "$lib/webapp/demoThemeSheets";
import { strFromU8, strToU8, unzipSync, zipSync } from "fflate";
import { DOMParser } from "@xmldom/xmldom";
import svgPolicy from "../../../../../backend/config/defaults/svg_policy.json";
import type { ThemeEntry } from "../../admin/appearanceOptions";
import type { components } from "../../api/openapi.generated";
import { DEV_MOCK } from "../previewMock";
import type { PreviewThemesCatalog } from "../previewMock/types";
import { demoPackageCss, demoThemePreview, demoThemePreviewImage } from "./themePreview";
import type { ThemeBuilder } from "../../theme/builder";
import { packageThemeEntry, shortThemeDescriptor } from "../../theme/builderPackage";
import { demoCompatReports } from "./themeCompat";
import { demoThemePictureUses, themeBuilderResponse, type DemoThemeStore } from "./themeBuilder";
import { addDemoThemePictureUses, fileDataUrl } from "./checkoutLayouts";

type Theme = ThemeEntry;
type Candidate = Omit<components["schemas"]["Candidate"], "theme"> & { theme: Theme };
type Operation = Omit<components["schemas"]["ImportRecord"], "candidates"> & {
  candidates: Candidate[];
};
type Installation = components["schemas"]["ThemeInstallation"];
export type DemoPackage = {
  source?: components["schemas"]["ThemeSource"];
  theme: Theme;
  files: Record<string, Uint8Array>;
  metadata: components["schemas"]["PackageMetadata"];
};
let generation = 0;
const packages = new Map<string, DemoPackage>();
const previewUrls = new Map<string, string>();
const history = new Map<string, DemoPackage[]>();
const operations = new Map<string, { record: Operation; packages: DemoPackage[] }>();
const receipts = new Map<string, { fingerprint: string; keys: string[] }>();
const protectedKeys = new Set(["dark", "light", "ascii", "windows95"]);

function themes(): Theme[] {
  return structuredClone(DEV_MOCK.config.themesCatalog?.themes || []) as Theme[];
}
/** The demo's name of an installed package's style sheet, by package. */
const sheets = new WeakMap<DemoPackage, Partial<Record<"css_file" | "base_css_file", string>>>();
/** Sheets still being kept: an answer that names one waits until other pages can read it. */
const keeping: Promise<unknown>[] = [];
/**
 * The style sheet of an installed package, as the server serves it (registry.css_layer):
 * in theme.custom for a package of contract 2 or with the editor's settings, in core.base
 * for an older one. The demo has no server, so the sheet is kept in the demo's storage
 * and named `demo-sheet:<id>` (`css_url`): the page that draws the theme, a preview tab
 * included, makes its own address for it.
 */
function packageSheet(item: DemoPackage, field: "css_file" | "base_css_file" = "css_file"): string {
  const file = String(item.theme[field] || "");
  if (!file || !item.files[file]) return "";
  const known = sheets.get(item)?.[field];
  if (known) return known;
  // The sheet a theme of the older format brought into the editor stays in core.base.
  const modern =
    field === "css_file" &&
    (Boolean(item.files["builder.json"]) || item.metadata.compatibility?.theme_api === 2);
  const { css, imports } = demoPackageCss(item, file);
  const text = `@layer ${THEME_CASCADE_LAYERS.join(", ")};\n${imports.join("\n")}\n@layer ${
    modern ? "theme.custom" : "core.base"
  } {\n${modern ? ROLES_RULE : ""}\n${css}\n}\n`;
  const name = DEMO_SHEET_PREFIX + demoSheetId(item.theme.key + field, text);
  keeping.push(storeDemoThemeSheet(item.theme.key + field, text));
  sheets.set(item, { ...sheets.get(item), [field]: name });
  return name;
}
function save(items: Theme[], defaultTheme?: string) {
  const catalog = {
    default_theme: defaultTheme || DEV_MOCK.config.themesCatalog?.default_theme || "dark",
    themes: items.map((theme) => {
      const item = packages.get(theme.key);
      if (!item) return theme;
      const url = packageSheet(item);
      const base = packageSheet(item, "base_css_file");
      const shown = url ? { ...theme, css_url: url } : { ...theme, css_file: "" };
      return base ? { ...shown, base_css_url: base } : { ...shown, base_css_file: "" };
    }),
  };
  DEV_MOCK.config.themesCatalog = catalog as PreviewThemesCatalog;
  DEV_MOCK.data.themes_catalog = structuredClone(catalog) as PreviewThemesCatalog;
}
function payload(options: RequestInit): Record<string, unknown> {
  try {
    const value: unknown = JSON.parse(String(options.body || "{}"));
    return value && typeof value === "object" ? (value as Record<string, unknown>) : {};
  } catch {
    throw { error: "invalid_payload" };
  }
}
function json(bytes?: Uint8Array): Record<string, unknown> {
  const value: unknown = JSON.parse(strFromU8(bytes || new Uint8Array()));
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw { error: "invalid_theme_manifest" };
  return value as Record<string, unknown>;
}
function assertSafeSvg(bytes: Uint8Array) {
  let svg: string;
  try {
    svg = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    throw { error: "unsafe_svg", detail: "SVG must be valid UTF-8 XML" };
  }
  if (/<!\s*(?:doctype|entity)\b|<\?(?!xml(?:\s|\?>))/i.test(svg))
    throw { error: "unsafe_svg", detail: "SVG contains unsafe markup" };
  const document = new DOMParser({
    onError() {
      throw { error: "unsafe_svg", detail: "SVG must be well-formed XML" };
    },
  }).parseFromString(svg, "image/svg+xml");
  if (document.documentElement?.tagName !== "svg" || document.doctype)
    throw { error: "unsafe_svg", detail: "SVG must have an SVG root" };
  const elements = new Set(svgPolicy.elements);
  const attributes = new Set(svgPolicy.attributes);
  const properties = new Set(svgPolicy.presentationProperties);
  for (const element of Array.from(document.getElementsByTagName("*"))) {
    if (
      !elements.has(element.tagName) ||
      (element.namespaceURI && element.namespaceURI !== "http://www.w3.org/2000/svg")
    )
      throw { error: "unsafe_svg", detail: "SVG contains an unsupported element" };
    for (const attribute of Array.from(element.attributes)) {
      if (attribute.name === "xmlns" || attribute.name === "xmlns:xlink") {
        const expected =
          attribute.name === "xmlns"
            ? "http://www.w3.org/2000/svg"
            : "http://www.w3.org/1999/xlink";
        if (attribute.value !== expected)
          throw { error: "unsafe_svg", detail: "SVG contains an unsupported namespace" };
        continue;
      }
      if (
        attribute.name !== "style" &&
        !attributes.has(attribute.name === "xlink:href" ? "href" : attribute.name)
      )
        throw { error: "unsafe_svg", detail: "SVG contains an unsupported attribute" };
      const value = attribute.value;
      if (
        /(?:javascript|vbscript|data)\s*:/i.test(value) ||
        (/^(?:href|xlink:href)$/.test(attribute.name) && !/^#[A-Za-z_][\w.:-]*$/.test(value)) ||
        /url\s*\(/i.test(value.replace(/url\s*\(\s*(["']?)(#[A-Za-z_][\w.:-]*)\1\s*\)/gi, ""))
      )
        throw { error: "unsafe_svg", detail: "SVG contains unsafe markup" };
      if (attribute.name === "style") assertSafeSvgStyle(value, properties);
      else if (properties.has(attribute.name))
        assertSafeSvgStyle(`${attribute.name}:${value}`, properties);
    }
  }
}
function assertSafeSvgStyle(style: string, properties: Set<string>) {
  const withoutLocalUrls = style.replace(/url\s*\(\s*(["']?)(#[A-Za-z_][\w.:-]*)\1\s*\)/gi, "");
  if (
    /\\|\/\*|\*\/|expression\s*\(|-moz-binding|behavior\s*:/i.test(style) ||
    /(?:javascript|vbscript|data):/i.test(style.replace(/\s+/g, "")) ||
    /url\s*\(/i.test(withoutLocalUrls) ||
    style.split(";").some((declaration) => {
      if (!declaration.trim()) return false;
      const separator = declaration.indexOf(":");
      const property = declaration.slice(0, separator).trim().toLowerCase();
      const value = declaration.slice(separator + 1).trim();
      return separator < 0 || !properties.has(property) || !value || /[{}@<>]/.test(value);
    })
  )
    throw { error: "unsafe_svg", detail: "SVG contains unsafe inline CSS" };
}
/** The settings of a package and the built-in theme they start from. */
function builderOf(files: DemoPackage["files"]): { builder: ThemeBuilder; base: unknown } | null {
  if (!files["builder.json"]) return null;
  const builder = json(files["builder.json"]) as ThemeBuilder;
  const base = builder.based_on && themes().find((theme) => theme.key === builder.based_on);
  return { builder, base: base || {} };
}
/** `theme.json` with the settings under it, as the server reads a package. */
function packageTheme(data: Theme, files: DemoPackage["files"]): Theme {
  const settings = builderOf(files);
  if (!settings) return data;
  const { builder, base } = settings;
  if (builder.custom_css && !data.css_file && !files["style.css"])
    throw { error: "custom_css_without_file" };
  return packageThemeEntry(data, builder, base) as Theme;
}
export function readDemoZip(bytes: Uint8Array): DemoPackage[] {
  if (!bytes.length || bytes.length > 20 * 1024 * 1024) throw { error: "archive_too_large" };
  let total = 0;
  let count = 0;
  const names = new Set<string>();
  const files = unzipSync(bytes, {
    filter(file) {
      const name = file.name.replace(/\/$/, "");
      if (
        ++count > 2000 ||
        !name ||
        name.startsWith("/") ||
        /[\\:]/.test(name) ||
        [...name].some((char) => char.charCodeAt(0) < 32) ||
        name.split("/").some((part) => part === ".." || part === "." || !part)
      )
        throw { error: "unsafe_path" };
      if (names.has(name.toLowerCase())) throw { error: "duplicate_path" };
      names.add(name.toLowerCase());
      total += file.originalSize;
      if (
        file.originalSize > 10 * 1024 * 1024 ||
        total > 100 * 1024 * 1024 ||
        file.originalSize > Math.max(1, file.size) * 200
      )
        throw { error: "archive_limit" };
      return !file.name.endsWith("/");
    },
  });
  let descriptors = Object.keys(files).filter(
    (name) => name.endsWith("/theme.json") || name === "theme.json"
  );
  const index = Object.keys(files).find((name) => name.endsWith("minishop-themes.json"));
  if (index) {
    const root = index.slice(0, -"minishop-themes.json".length);
    const entries = json(files[index]).themes;
    if (!Array.isArray(entries)) throw { error: "invalid_collection" };
    descriptors = entries.map((entry) => root + String(entry.path) + "/theme.json");
  }
  if (!descriptors.length || descriptors.length > 20) throw { error: "no_themes_found" };
  return descriptors.map((name) => {
    const data = json(files[name]);
    const prefix = name.slice(0, -"theme.json".length);
    if (typeof data.key !== "string" || !/^[a-z0-9][a-z0-9_-]{0,63}$/.test(data.key))
      throw { error: "invalid_theme_manifest" };
    const themeFiles = Object.fromEntries(
      Object.entries(files)
        .filter(([file]) => file.startsWith(prefix))
        .map(([file, content]) => [file.slice(prefix.length), content])
    );
    for (const [file, content] of Object.entries(themeFiles)) {
      if (/\.svg$/i.test(file)) assertSafeSvg(content);
    }
    const theme = packageTheme(data as Theme, themeFiles);
    const metadata = themeFiles["theme-package.json"]
      ? (json(themeFiles["theme-package.json"]) as components["schemas"]["PackageMetadata"])
      : {
          author: null,
          effects: null,
          homepage: "",
          license: "",
          preview: "",
          schema_version: 1 as const,
          version: "",
        };
    if (
      Object.keys(themeFiles).some(
        (file) =>
          /\.(?:js|html|exe|sh)$/i.test(file) &&
          !(
            metadata.schema_version === 2 &&
            file === metadata.effects?.entry &&
            file.endsWith(".js")
          )
      )
    )
      throw { error: "unsupported_theme_file" };
    return { theme, files: themeFiles, metadata };
  });
}
async function builtinPackage(key: string): Promise<DemoPackage> {
  if (!protectedKeys.has(key)) {
    const theme = themes().find((item) => item.key === key);
    if (!theme) throw { error: "theme_not_found" };
    return {
      theme,
      files: { "theme.json": strToU8(JSON.stringify(theme)) },
      metadata: {
        schema_version: 1,
        version: "",
        author: null,
        effects: null,
        homepage: "",
        license: "",
        preview: "",
      },
    };
  }
  const bytes = new Uint8Array(
    await (await fetch("/demo/theme-starters/" + key + ".zip")).arrayBuffer()
  );
  return readDemoZip(bytes)[0];
}
function samePackage(left: DemoPackage, right: DemoPackage): boolean {
  const names = Object.keys(left.files);
  return (
    names.length === Object.keys(right.files).length &&
    names.every((name) => {
      const a = left.files[name],
        b = right.files[name];
      return b && a.length === b.length && a.every((value, index) => value === b[index]);
    })
  );
}
// The public docs demo models consent UI, but never executes uploaded JavaScript.
const effectsEnabled = new Set<string>();
function installation(
  theme: Theme,
  compat: components["schemas"]["CompatSummary"] | null = null
): Installation {
  const item = packages.get(theme.key);
  return {
    key: theme.key,
    protected: protectedKeys.has(theme.key),
    compat,
    managed: Boolean(item),
    version: item?.metadata.version || "",
    metadata: item?.metadata || null,
    digest: "",
    effects_digest: "",
    effects_enabled: effectsEnabled.has(theme.key),
    effects_policy: 1,
    modified: false,
    can_rollback: Boolean(history.get(theme.key)?.length),
    has_builder: Boolean(item?.files["builder.json"]),
    has_hidden_look: Boolean(
      item?.files["builder.json"] &&
      item.source?.kind !== "builder" &&
      hasValues(ownLook(item, theme))
    ),
    source:
      item?.source ||
      (item
        ? {
            kind: "archive",
            label: "ZIP",
            commit: "",
            ref: "",
            subdir: "",
            url: "",
            copied_from: "",
            migrated_from: "",
            migration: null,
          }
        : null),
    preview_url:
      previewUrls.get(theme.key) ||
      (!item && protectedKeys.has(theme.key)
        ? "/demo/runtime/themes/" + theme.key + "/preview.webp"
        : ""),
  };
}
type Values = Record<string, string | number>;
type LookSide = { tokens?: Values; variants?: Record<string, Values> };
const plainTokens = (tokens: unknown): Values =>
  Object.fromEntries(
    Object.entries((tokens || {}) as Values).filter(
      ([name, value]) => name !== "color_scheme" && value !== null && value !== undefined
    )
  );
const changedTokens = (now: unknown, before: unknown): Values => {
  const theirs = plainTokens(before);
  return Object.fromEntries(
    Object.entries(plainTokens(now)).filter(([name, value]) => theirs[name] !== value)
  );
};
const hasValues = (look: LookSide) =>
  [look.tokens, ...Object.values(look.variants || {})].some(
    (side) => Object.keys(side || {}).length
  );
/** The owner's values over the package's: what the catalogue has otherwise. */
function ownLook(item: DemoPackage, shown: Theme): LookSide {
  const author = (item.theme.variants || {}) as Record<string, Values>;
  const variants = (shown.variants || {}) as Record<string, Values>;
  return {
    tokens: changedTokens(shown.tokens, item.theme.tokens),
    variants: Object.fromEntries(
      Object.entries(author)
        .map(([scheme, tokens]) => [scheme, changedTokens(variants[scheme], tokens)] as const)
        .filter(([, values]) => Object.keys(values).length)
    ),
  };
}
/** «Colours and logo»: the owner's values over the package's, as `owner_look.py` keeps them. */
function themeLook(key: string, body: Record<string, unknown> | null) {
  const item = packages.get(key);
  const shown = themes().find((theme) => theme.key === key);
  if (!item || !shown) throw { error: "theme_not_found" };
  const own = body?.own as LookSide | undefined;
  const nothing = own && !hasValues(own);
  if (!nothing && (item.source?.kind === "builder" || item.files["builder.json"]))
    throw { error: "theme_has_settings" };
  const author = (item.theme.variants || {}) as Record<string, Values>;
  if (body) {
    if (body.expected_generation !== generation) throw { error: "catalog_changed" };
    const own = body.own as LookSide;
    save(
      themes().map((theme) =>
        theme.key !== key
          ? theme
          : {
              ...theme,
              tokens: { ...item.theme.tokens, ...own.tokens },
              variants: Object.fromEntries(
                Object.entries(author).map(([scheme, tokens]) => [
                  scheme,
                  { ...tokens, ...own.variants?.[scheme] },
                ])
              ),
            }
      )
    );
    generation++;
    return { ok: true, generation, keys: [key] };
  }
  const opens = String(item.theme.active_variant || item.theme.tokens?.color_scheme || "dark");
  return {
    ok: true,
    generation,
    schemes: [opens, ...["dark", "light"].filter((name) => name !== opens && author[name])],
    author: {
      tokens: plainTokens(item.theme.tokens),
      variants: Object.fromEntries(
        Object.entries(author).map(([scheme, tokens]) => [scheme, plainTokens(tokens)])
      ),
    },
    own: ownLook(item, shown),
  };
}
/** A theme of the editor takes in its own ZIP and stays one, as on the server. */
function staysInEditor(previous: DemoPackage | undefined, next: DemoPackage): boolean {
  return previous?.source?.kind === "builder" && !next.source && Boolean(builderOf(next.files));
}
function leavesEditor(item: DemoPackage): string[] {
  const previous = packages.get(item.theme.key);
  if (previous?.source?.kind !== "builder" || staysInEditor(previous, item)) return [];
  return [builderOf(item.files) ? "editor_theme_repository" : "editor_theme_replaced"];
}
/** The library as the theme editor's demo API sees it (`themeBuilder.ts`). */
const builderStore: DemoThemeStore = {
  generation: () => generation,
  changed: () => ++generation,
  get: (key) => packages.get(key),
  history: (key) => history.get(key) || [],
  put(key, item) {
    const previous = packages.get(key);
    if (previous) history.set(key, [previous, ...(history.get(key) || [])].slice(0, 5));
    packages.set(key, item);
  },
  themes,
  save: (items) => save(items),
  builtin: (key) => protectedKeys.has(key),
};

addDemoThemePictureUses((url) => demoThemePictureUses(builderStore, url));

export function themePackageResponse(
  path: string,
  options: RequestInit
): Promise<unknown> | undefined {
  if (path !== "/admin/themes" && !path.startsWith("/admin/themes/")) return undefined;
  const builder = themeBuilderResponse(path, options, builderStore);
  if (builder) return builder;
  return handle(path, options)
    .then(async (answer) => {
      await Promise.all(keeping.splice(0));
      return answer;
    })
    .catch((error: unknown) => ({
      ok: false,
      error:
        error && typeof error === "object" && "error" in error ? error.error : "invalid_archive",
    }));
}
async function handle(path: string, options: RequestInit): Promise<unknown> {
  const url = new URL(path, "https://demo.invalid");
  const parts = url.pathname.split("/");
  const method = options.method || "GET";
  if (url.pathname === "/admin/themes") {
    if (method === "PUT") {
      const body = payload(options);
      if (body.expected_generation !== undefined && body.expected_generation !== generation)
        throw { error: "catalog_changed" };
      const catalog = body.catalog as { themes: Theme[]; default_theme: string };
      save(catalog.themes, catalog.default_theme);
      generation++;
    }
    return {
      ok: true,
      generation,
      themes_dir: "data/themes",
      exists: true,
      catalog: structuredClone(DEV_MOCK.config.themesCatalog),
    };
  }
  if (url.pathname === "/admin/themes/library") {
    const reports = await demoCompatReports();
    return {
      ok: true,
      generation,
      writable: true,
      reason: "",
      max_archive_bytes: 20 * 1024 * 1024,
      installations: themes()
        .filter((theme) => !theme.hidden && !theme.variant_alias_for)
        .map((theme) => installation(theme, reports[theme.key]?.summary ?? null)),
    };
  }
  if (url.pathname === "/admin/themes/imports" && method === "POST") {
    let items: DemoPackage[];
    let label: string;
    if (options.body instanceof FormData) {
      const file = options.body.get("file");
      if (!(file instanceof File)) throw { error: "archive_file_required" };
      label = file.name;
      items = readDemoZip(new Uint8Array(await file.arrayBuffer()));
    } else {
      const body = payload(options);
      const source = new URL(String(body.url));
      if (
        source.protocol !== "https:" ||
        !["github.com", "gitlab.com"].includes(source.hostname) ||
        source.username ||
        source.password ||
        source.port
      )
        throw { error: "repository_host_not_supported" };
      label = source.host + source.pathname;
      items = readDemoZip(
        new Uint8Array(await (await fetch("/demo/theme-examples.zip")).arrayBuffer())
      );
      for (const item of items)
        item.source = {
          kind: source.hostname === "github.com" ? "github" : "gitlab",
          label,
          copied_from: "",
          migrated_from: "",
          migration: null,
          url: String(body.url),
          ref: String(body.ref || "main"),
          subdir: String(body.subdir || ""),
          commit: "",
        };
    }
    const candidates: Candidate[] = items.map((item) => ({
      compat: null,
      detail: "",
      digest: "",
      effects_digest: "",
      size: Object.values(item.files).reduce((total, bytes) => total + bytes.length, 0),
      key: item.theme.key,
      path: item.theme.key,
      theme: item.theme,
      metadata: item.metadata,
      files: Object.keys(item.files).length,
      error: protectedKeys.has(item.theme.key)
        ? "protected_theme"
        : items.filter((other) => other.theme.key === item.theme.key).length > 1
          ? "duplicate_theme_key"
          : // Both contracts, as the server takes them; a package with the editor's settings is of 2.
            item.metadata.compatibility?.theme_api &&
              ![1, 2].includes(item.metadata.compatibility.theme_api)
            ? "incompatible_theme_api"
            : "",
      warnings: leavesEditor(item),
    }));
    const record: Operation = {
      id: crypto.randomUUID().replaceAll("-", ""),
      actor: 1,
      created_at: Date.now() / 1000,
      state: "ready",
      generation,
      error: "",
      detail: "",
      source: {
        kind: "archive",
        label,
        commit: "",
        ref: "",
        subdir: "",
        url: "",
        copied_from: "",
        migrated_from: "",
        migration: null,
      },
      candidates,
      installed: [],
    };
    operations.set(record.id, { record, packages: items });
    return { ok: true, operation: record };
  }
  if (parts[3] === "imports") {
    const operation = operations.get(parts[4]);
    if (!operation) throw { error: "import_not_found" };
    if (Date.now() / 1000 - operation.record.created_at > 1800) throw { error: "import_expired" };
    if (parts[5] === "effects-preview") throw { error: "theme_preview_unavailable" };
    if (parts[5] === "preview") {
      const item = operation.packages.find((item) => item.theme.key === parts[6]);
      if (!item || operation.record.state !== "ready") throw { error: "import_not_ready" };
      return demoThemePreviewImage(item);
    }
    if (method === "DELETE") {
      operation.record.state = "cancelled";
      return { ok: true, operation: operation.record };
    }
    if (parts[5] === "install") {
      const body = payload(options);
      const choices = body.choices as components["schemas"]["InstallChoice"][];
      const receiptKey = operation.record.id + ":" + String(body.idempotency_key);
      const fingerprint = JSON.stringify(body);
      const receipt = receipts.get(receiptKey);
      if (receipt) {
        if (receipt.fingerprint !== fingerprint) throw { error: "idempotency_conflict" };
        return { ok: true, generation, keys: receipt.keys, refused_files: [] };
      }
      if (operation.record.state !== "ready") throw { error: "import_not_ready" };
      if (body.expected_generation !== generation) throw { error: "catalog_changed" };
      const current = themes();
      for (const choice of choices) {
        const candidate = operation.record.candidates?.find((item) => item.key === choice.key);
        if (!candidate || candidate.error || protectedKeys.has(choice.key))
          throw { error: candidate?.error || "invalid_theme_selection" };
        if (current.some((theme) => theme.key === choice.key) && choice.action === "install")
          throw { error: "theme_exists" };
      }
      for (const choice of choices) {
        const item = operation.packages.find((item) => item.theme.key === choice.key);
        if (!item) continue;
        if (item.metadata.effects && choice.effects === "allow") effectsEnabled.add(choice.key);
        else effectsEnabled.delete(choice.key);
        const previous = packages.get(choice.key);
        if (previous && !samePackage(previous, item))
          history.set(choice.key, [previous, ...(history.get(choice.key) || [])].slice(0, 5));
        // As the server records it: the package keeps the source it was installed from.
        packages.set(choice.key, {
          ...structuredClone(item),
          source: staysInEditor(previous, item)
            ? previous?.source
            : item.source || structuredClone(operation.record.source),
        });
        const existing = current.findIndex((theme) => theme.key === choice.key);
        // Over a theme of the editor there are no owner's edits to keep: it is its package.
        if (existing >= 0 && previous?.source?.kind === "builder")
          current[existing] = {
            ...item.theme,
            enabled: current[existing].enabled,
            default: current[existing].default,
          };
        else if (existing >= 0)
          current[existing] = {
            ...item.theme,
            ...current[existing],
            tokens: { ...item.theme.tokens, ...current[existing].tokens },
          };
        else current.push({ ...item.theme, default: false });
      }
      save(current);
      generation++;
      operation.record.state = "installed";
      const keys = choices.map((choice) => choice.key);
      receipts.set(receiptKey, { fingerprint, keys });
      return { ok: true, generation, keys, refused_files: [] };
    }
    return { ok: true, operation: operation.record };
  }
  if (parts[3] === "library" && parts[4]) {
    const key = decodeURIComponent(parts[4]);
    if (parts[5] === "compat" && method === "GET") {
      const report = (await demoCompatReports())[key];
      if (!report) throw { error: "theme_not_found" };
      return { ok: true, ...report };
    }
    if (parts[5] === "effects-preview") throw { error: "theme_preview_unavailable" };
    if (parts[5] === "look") return themeLook(key, method === "PUT" ? payload(options) : null);
    if (parts[5] === "preview") {
      if (method === "POST") {
        // The picture itself, as the upload in the demo has no server to keep it.
        const file = options.body instanceof FormData ? options.body.get("file") : null;
        if (!(file instanceof File)) throw { error: "preview_file_required" };
        previewUrls.set(key, await fileDataUrl(file));
        generation++;
        return { ok: true, preview_url: previewUrls.get(key) };
      }
      const item = packages.get(key) || (await builtinPackage(key));
      const current = themes().find((theme) => theme.key === key);
      return demoThemePreview(
        { ...item, theme: { ...item.theme, ...current, css_file: item.theme.css_file } },
        url.searchParams.get("variant") || "dark"
      );
    }
    const body = payload(options);
    if (body.expected_generation !== generation) throw { error: "catalog_changed" };
    if (protectedKeys.has(key)) throw { error: "protected_theme" };
    if (parts[5] === "effects") {
      if (body.enabled === true) effectsEnabled.add(key);
      else effectsEnabled.delete(key);
      generation++;
      return { ok: true, generation, keys: [key] };
    }
    if (method === "DELETE") {
      if (DEV_MOCK.config.themesCatalog?.default_theme === key) throw { error: "active_theme" };
      packages.delete(key);
      effectsEnabled.delete(key);
      save(themes().filter((theme) => theme.key !== key));
    } else if (parts[5] === "rollback") {
      effectsEnabled.delete(key);
      const previous = history.get(key)?.shift();
      if (!previous) throw { error: "no_previous_version" };
      const current = packages.get(key);
      if (current) history.get(key)?.unshift(current);
      packages.set(key, previous);
      // A theme of the editor is its revision; an installed one keeps the owner's edits.
      const own = previous.source?.kind === "builder";
      save(
        themes().map((theme) =>
          theme.key !== key
            ? theme
            : own
              ? { ...theme, ...previous.theme, enabled: theme.enabled }
              : { ...previous.theme, ...theme }
        )
      );
    }
    generation++;
    return { ok: true, generation, keys: [key] };
  }
  if (url.pathname === "/admin/themes/export") {
    const body = payload(options);
    const output: Record<string, Uint8Array> = {};
    for (const key of body.keys as string[]) {
      const item = packages.get(key) || (await builtinPackage(key));
      const newKey = String(body.new_key || key);
      if (
        body.new_key &&
        (!/^[a-z0-9][a-z0-9_-]{0,63}$/.test(newKey) ||
          (protectedKeys.has(newKey) && newKey !== key))
      )
        throw { error: "protected_theme" };
      for (const [name, bytes] of Object.entries(item.files)) {
        let content = bytes;
        if (name === "theme.json") {
          const settings = builderOf(item.files);
          const shown = body.include_overrides && themes().find((theme) => theme.key === key);
          const theme: Record<string, unknown> = {
            ...(shown || item.theme),
            key: newKey,
            default: false,
            hidden: settings ? undefined : false,
            // The demo's own addresses of the sheets stay in the demo.
            css_file: item.theme.css_file,
            css_url: undefined,
            base_css_file: item.theme.base_css_file,
            base_css_url: undefined,
          };
          const written = settings
            ? shortThemeDescriptor(theme, settings.builder, settings.base)
            : theme;
          content = strToU8(JSON.stringify(written, null, 2));
        } else if (name.endsWith(".css") && newKey !== key) {
          content = strToU8(strFromU8(bytes).replaceAll("theme-key-" + key, "theme-key-" + newKey));
        }
        output[newKey + "/" + name] = content;
      }
    }
    return new Blob([new Uint8Array(zipSync(output)).buffer], { type: "application/zip" });
  }
  throw { error: "not_found" };
}
