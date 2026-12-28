/**
 * Admin API of the theme editor ("Appearance" → a theme → "Customize").
 *
 * Themes made in the editor are revisions of a package in the theme library
 * (`backend/config/theme_packages/builder_revisions.py`); rolling one back is
 * the library's rollback. Failures are thrown as the server's error body.
 */
import type { components } from "$lib/api/openapi.generated";
import type { BuilderBase, ThemeBuilder } from "$lib/theme/builder";
import { builtApiPath, unwrap } from "$lib/webapp/publicApi";
import type { AdminApi } from "./checkoutLayoutsApi";

type ApiTheme = components["schemas"]["BuilderThemeOut"];

/** A theme as the editor opens it. */
export type BuilderTheme = Omit<ApiTheme, "builder" | "draft"> & {
  builder: ThemeBuilder;
  draft: {
    builder: ThemeBuilder;
    custom_css: string;
    migrated_css?: string;
    saved_at: number;
  } | null;
};

/** A refusal of the server: `errors.path` points at the setting (`builder.style.shape.radius`). */
export type ThemeBuilderApiError = {
  ok: false;
  error: string;
  message?: string;
  errors?: { path?: string };
};

// The server spells "not set" as null; the editor's type leaves such fields out.
function withoutNulls<T>(value: unknown): T {
  return JSON.parse(JSON.stringify(value, (_key, item) => (item === null ? undefined : item)));
}

function themePath(key: string) {
  return builtApiPath<"/api/admin/themes/builder/{key}">(
    `/admin/themes/builder/${encodeURIComponent(key)}`
  );
}

function draftPath(key: string) {
  return builtApiPath<"/api/admin/themes/builder/{key}/draft">(
    `/admin/themes/builder/${encodeURIComponent(key)}/draft`
  );
}

export async function readBuilderTheme(api: AdminApi, key: string): Promise<BuilderTheme> {
  const result = unwrap(await api(themePath(key)));
  return {
    ...result,
    builder: withoutNulls<ThemeBuilder>(result.builder),
    draft: result.draft ? withoutNulls<BuilderTheme["draft"]>(result.draft) : null,
  };
}

/** A new theme from a built-in base: its key and the library's generation after it. */
export async function createBuilderTheme(
  api: AdminApi,
  basedOn: BuilderBase | null,
  name: string,
  generation: number,
  /** An installed theme with the editor's settings: the new theme is its copy. */
  copyOf = "",
  /** What the owner made of the built-in theme: the first revision, or no theme at all. */
  draft?: { builder: ThemeBuilder; custom_css: string }
): Promise<{ key: string; generation: number }> {
  const body = copyOf
    ? { copy_of: copyOf, name, expected_generation: generation }
    : { based_on: basedOn, name, expected_generation: generation, ...(draft && { draft }) };
  const result = unwrap(
    await api("/admin/themes/builder", { method: "POST" as const, body: JSON.stringify(body) })
  );
  return { key: result.keys?.[0] || "", generation: result.generation };
}

/** The library changed after the page read it: a fresh read lets the same step go again. */
export function changedElsewhere(cause: unknown): boolean {
  const code = themeBuilderErrorCode(cause);
  return code === "catalog_changed" || code === "registry_changed";
}

/**
 * A new theme, as `createBuilderTheme`; when the library changed after the page read it
 * (another tab, another admin, settings moved after an update), it reads the library again
 * (`reload`) and tries once more with the new generation.
 */
export async function createBuilderThemeAfresh(
  api: AdminApi,
  basedOn: BuilderBase | null,
  name: string,
  library: { readonly generation: number; refresh: () => Promise<void> },
  /** An installed theme with the editor's settings: the new theme is its copy. */
  copyOf = ""
): Promise<{ key: string; generation: number }> {
  try {
    return await createBuilderTheme(api, basedOn, name, library.generation, copyOf);
  } catch (cause) {
    if (!changedElsewhere(cause)) throw cause;
    await library.refresh();
    return await createBuilderTheme(api, basedOn, name, library.generation, copyOf);
  }
}

/** Saves the settings as a new revision; returns the library's generation. */
export async function publishBuilderTheme(
  api: AdminApi,
  key: string,
  builder: ThemeBuilder,
  customCss: string,
  generation: number,
  /** The sheet a theme of the older format brought, as the owner left it. */
  migratedCss = ""
): Promise<number> {
  const body = {
    builder,
    custom_css: customCss,
    migrated_css: migratedCss,
    expected_generation: generation,
  };
  const result = unwrap(
    await api(themePath(key), { method: "PUT" as const, body: JSON.stringify(body) })
  );
  return result.generation;
}

/**
 * «Save» of the editor: a revision of the theme, or a theme of the shop's own from a
 * built-in one; returns its key. The library's generation moves with anything done to any
 * theme (another one made active in another tab): while this theme is the one that was
 * opened, the same step goes again. Saved elsewhere meanwhile, it is a refusal.
 */
export async function saveBuilderTheme(
  api: AdminApi,
  opened: Pick<BuilderTheme, "key" | "builtin" | "digest" | "generation">,
  parts: { builder: ThemeBuilder; css: string; migrated: string },
  /** The name of the theme a built-in one becomes. */
  name: string
): Promise<string> {
  const { key, builtin, digest } = opened;
  const { builder, css, migrated } = parts;
  const step = async (generation: number) => {
    if (!builtin) {
      await publishBuilderTheme(api, key, builder, css, generation, migrated);
      return key;
    }
    const base = builder.based_on || (key as BuilderBase);
    const draft = { builder, custom_css: css };
    return (await createBuilderTheme(api, base, name, generation, "", draft)).key;
  };
  try {
    return await step(opened.generation);
  } catch (cause) {
    if (!changedElsewhere(cause)) throw cause;
    const now = await readBuilderTheme(api, key);
    if (now.digest !== digest) throw cause;
    return await step(now.generation);
  }
}

export async function saveBuilderDraft(
  api: AdminApi,
  key: string,
  builder: ThemeBuilder,
  customCss: string,
  migratedCss = ""
): Promise<void> {
  const body = { builder, custom_css: customCss, migrated_css: migratedCss };
  unwrap(await api(draftPath(key), { method: "PUT" as const, body: JSON.stringify(body) }));
}

export async function discardBuilderDraft(api: AdminApi, key: string): Promise<void> {
  unwrap(await api(draftPath(key), { method: "DELETE" as const }));
}

export function themeBuilderErrorCode(cause: unknown): string {
  return cause && typeof cause === "object" && "error" in cause ? String(cause.error || "") : "";
}

export function themeBuilderErrorPath(cause: unknown): string {
  const errors =
    cause && typeof cause === "object" && "errors" in cause
      ? (cause as ThemeBuilderApiError).errors
      : undefined;
  return String(errors?.path || "");
}

/** A font for a role of the theme: kept in the media library, named by its address. */
export async function uploadThemeFont(api: AdminApi, file: File): Promise<string> {
  const data = new FormData();
  data.append("file", file);
  return unwrap(await api("/admin/appearance/fonts", { method: "POST" as const, body: data })).url;
}
