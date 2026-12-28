/**
 * «Move into the editor»: a theme of the older format (a ZIP with CSS, no settings)
 * becomes a new theme of the editor (`backend/config/theme_packages/migrate.py`). The
 * original stays as it was. What the move could not turn into settings stays in the
 * moved sheet (`migrated.css`, served in core.base under the settings) and is listed in
 * plain words: the report kept with the new theme.
 */
import type { components } from "$lib/api/openapi.generated";
import type { ThemeBuilder } from "$lib/theme/builder";
import { setKey } from "$lib/builder/edits";
import { builtApiPath, unwrap } from "$lib/webapp/publicApi";
import type { AdminApi } from "./checkoutLayoutsApi";
import type { ThemeSection } from "./themeEditor";

export type MigrationReport = components["schemas"]["MigrationReport"];
export type MigrationItem = components["schemas"]["MigrationItem"];
export type MigrationPreview = components["schemas"]["MigrationPreviewOut"];

/** What moving `key` gives: the new theme's name and the report. */
export async function readThemeMigration(api: AdminApi, key: string): Promise<MigrationPreview> {
  const path = builtApiPath<"/api/admin/themes/builder/migration/{key}">(
    `/admin/themes/builder/migration/${encodeURIComponent(key)}`
  );
  return unwrap(await api(path));
}

/** Makes the new theme; its key. */
export async function migrateTheme(
  api: AdminApi,
  source: string,
  name: string,
  generation: number
): Promise<string> {
  const body = { source, name, expected_generation: generation };
  const result = unwrap(
    await api("/admin/themes/builder/migrate", {
      method: "POST" as const,
      body: JSON.stringify(body),
    })
  );
  return result.keys?.[0] || "";
}

/** A picture or a font of the theme's package into the media library: its address there. */
export async function adoptThemeFile(
  api: AdminApi,
  key: string,
  path: string,
  kind: "picture" | "font"
): Promise<string> {
  const address = builtApiPath<"/api/admin/themes/builder/{key}/adopt">(
    `/admin/themes/builder/${encodeURIComponent(key)}/adopt`
  );
  return unwrap(
    await api(address, { method: "POST" as const, body: JSON.stringify({ path, kind }) })
  ).url;
}

/**
 * The new theme's name: «<name> (editor)», then «<name> (editor 2)»… while a theme of
 * the shop has it; moving again never takes the name of the earlier copy.
 */
export function migrationName(name: (n: number) => string, taken: readonly string[]): string {
  const used = new Set(taken.map((title) => title.trim().toLocaleLowerCase()));
  for (let n = 1; n < 100; n += 1) {
    const candidate = name(n);
    if (!used.has(candidate.trim().toLocaleLowerCase())) return candidate;
  }
  return name(100);
}

/** The sections of the editor the report's items point at; the rest have none. */
const EDITOR_SECTIONS: ReadonlySet<string> = new Set<ThemeSection>([
  "type",
  "backdrop",
  "home",
  "nav",
  "devices",
  "bonuses",
  "support",
  "settings",
  "dialogs",
]);

export function migrationSection(item: MigrationItem): ThemeSection | null {
  return EDITOR_SECTIONS.has(item.section) ? (item.section as ThemeSection) : null;
}

/** The kinds the report lists, the owner's actions first. */
export const MIGRATION_CODES = [
  "script",
  "background_image",
  "element_picture",
  "own_font",
  "gradient",
  "motion",
  "script_state",
  "rules",
  "unscoped",
  "script_only",
] as const satisfies readonly MigrationItem["code"][];

/** The report's items in the order of their kinds. */
export function migrationItems(report: MigrationReport | null | undefined): MigrationItem[] {
  const order = (item: MigrationItem) => MIGRATION_CODES.indexOf(item.code);
  return [...(report?.left ?? [])].sort((a, b) => order(a) - order(b));
}

/** «Move into "Background"»: the picture behind the screens of both schemes. */
export function withBackdropPicture(builder: ThemeBuilder, url: string): ThemeBuilder {
  let next = setKey(builder, "style.background.kind", "media");
  for (const scheme of ["dark", "light"])
    next = setKey(next, `style.background.media.${scheme}`, url);
  return next;
}

/** «Make it a role's font»: the interface's font, a file of the media library. */
export function withRoleFont(builder: ThemeBuilder, url: string): ThemeBuilder {
  return setKey(builder, "style.type.ui", { file: url });
}

/** An address of a sheet that names a file of the package: `img/sky.webp`, `./fonts/a.woff2`. */
const PACKAGE_FILE = String.raw`(?![a-z][a-z0-9+.-]*:|\/|#)`;
const FILE_ADDRESS = new RegExp(String.raw`url\(\s*(['"]?)${PACKAGE_FILE}([^'")]+)\1\s*\)`, "gi");
const IMAGE_SET = /image-set\((?:[^()]|\([^()]*\))*\)/gi;
const SET_ADDRESS = new RegExp(
  String.raw`(image-set\(\s*|,\s*)(['"])${PACKAGE_FILE}([^'"]+)\2`,
  "gi"
);

/**
 * A sheet of the theme in the editor's preview: it stands in the page's own <style>, so
 * its addresses (`url(img/sky.webp)`) point into the package, where the server serves
 * the sheet from (`relocate_css`).
 */
export function rebasedSheet(css: string, file: string | ((path: string) => string)): string {
  const address = typeof file === "string" ? (path: string) => file + path : file;
  return css
    .replace(FILE_ADDRESS, (_match, quote: string, path: string) => {
      return `url(${quote}${address(path.trim())}${quote})`;
    })
    .replace(IMAGE_SET, (set) =>
      set.replace(
        SET_ADDRESS,
        (_match, before: string, quote: string, path: string) =>
          `${before}${quote}${address(path)}${quote}`
      )
    );
}

/** Where the server serves the files of a theme's revision. */
export function revisionAssets(key: string, digest: string): string {
  return `/webapp-theme-assets/${encodeURIComponent(key)}/revisions/${encodeURIComponent(digest)}/`;
}

/**
 * Where the files of the theme open in the editor are: the revision the draft was taken
 * from has them all. The demo has no server and names each file itself (`asset_urls`);
 * the server never gives such a field. A built-in theme has no package of its own.
 */
export function editedAssets(
  theme: { key: string; digest?: string; asset_urls?: Record<string, string> } | null
): string | ((path: string) => string) {
  const named = theme?.asset_urls;
  if (named) return (path) => named[path.replace(/^\.\//, "").split(/[?#]/)[0]] || path;
  return theme?.digest ? revisionAssets(theme.key, theme.digest) : "";
}
