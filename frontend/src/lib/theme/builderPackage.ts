/**
 * `theme.json` of a package with settings, as the server reads and writes it
 * (`backend/config/theme_packages/builder_entry.py`): `builder.json` and the built-in
 * theme it starts from give the entry, what `theme.json` sets itself wins, and the ZIP
 * carries only that. The demo uses it.
 */
import type { ThemeBuilder } from "./builder";
import { builderThemeEntry, onlyScheme } from "./builderCompile";

type Entry = Record<string, unknown>;

/** What a package of the editor always says itself. */
const DESCRIPTOR_FIELDS = ["key", "names", "css_file", "base_css_file"];

function record(value: unknown): Entry {
  return value && typeof value === "object" && !Array.isArray(value) ? { ...(value as Entry) } : {};
}

function same(left: unknown, right: unknown): boolean {
  return JSON.stringify(left) === JSON.stringify(right);
}

function differing(value: unknown, base: unknown): Entry {
  const known = record(base);
  return Object.fromEntries(
    Object.entries(record(value)).filter(([name, item]) => !same(item, known[name]))
  );
}

/** The entry of a package: the settings over `base`, and `descriptor` over them. */
export function packageThemeEntry(descriptor: Entry, builder: ThemeBuilder, base: unknown): Entry {
  const compiled = builderThemeEntry(String(descriptor.key || ""), builder, base);
  const given = Object.fromEntries(
    Object.entries(descriptor).filter(([, value]) => value !== null && value !== undefined)
  );
  const tokens = record(given.tokens);
  const own = record(given.variants);
  const settings = builder.style?.variants || {};
  const schemes = record(compiled.variants);
  // A theme.json that names its schemes keeps them: a scheme of the base is not added.
  const names = Object.keys(own).length
    ? [...new Set([...Object.keys(own), ...Object.keys(settings)])]
    : Object.keys(schemes);
  const variants = Object.fromEntries(
    names.map((name) => {
      const set = settings[name as keyof typeof settings]?.tokens || {};
      const inherited = Object.entries(record(schemes[name])).filter(
        ([token]) => !Object.hasOwn(tokens, token) || Object.hasOwn(set, token)
      );
      return [name, { ...Object.fromEntries(inherited), ...record(own[name]) }];
    })
  );
  const only = onlyScheme(builder);
  return {
    ...compiled,
    ...given,
    tokens: { ...record(compiled.tokens), ...tokens },
    looks: { ...record(compiled.looks), ...record(given.looks) },
    ...(names.length ? { variants } : {}),
    ...(only ? { variants: { [only]: record(variants[only]) }, active_variant: only } : {}),
  };
}

/**
 * What `theme.json` must say though the settings give the same value, as `_over_schemes()`: a
 * token it sets for the whole theme ("") puts the schemes of the base out, so the one that
 * did stays, and so does the value a scheme has beside such a token.
 */
function overSchemes(entry: Entry, compiled: Entry, builder: ThemeBuilder): Record<string, Entry> {
  const base = record(compiled.tokens);
  const given = record(compiled.variants);
  const schemes = Object.entries(record(entry.variants));
  const whole = Object.fromEntries(
    Object.entries(record(entry.tokens)).filter(
      ([name, value]) =>
        !same(value, base[name]) ||
        schemes.some(
          ([scheme, tokens]) =>
            Object.hasOwn(record(given[scheme]), name) && !Object.hasOwn(record(tokens), name)
        )
    )
  );
  const out: Record<string, Entry> = { "": whole };
  for (const [scheme, tokens] of schemes) {
    const settings = builder.style?.variants?.[scheme as "light" | "dark"]?.tokens || {};
    out[scheme] = Object.fromEntries(
      Object.entries(record(tokens)).filter(
        ([name]) => Object.hasOwn(whole, name) && !Object.hasOwn(settings, name)
      )
    );
  }
  return out;
}

/** The `theme.json` to write beside `builder.json`: what the settings do not say. */
export function shortThemeDescriptor(entry: Entry, builder: ThemeBuilder, base: unknown): Entry {
  const compiled = builderThemeEntry(String(entry.key || ""), builder, base);
  const over = overSchemes(entry, compiled, builder);
  const out: Entry = {};
  for (const [name, value] of Object.entries(entry)) {
    if (value === null || value === undefined) continue;
    const known = compiled[name];
    if (DESCRIPTOR_FIELDS.includes(name)) out[name] = value;
    else if (name === "variants") {
      const schemes = Object.fromEntries(
        Object.entries(record(value)).map(([scheme, tokens]) => [
          scheme,
          { ...differing(tokens, record(known)[scheme]), ...over[scheme] },
        ])
      );
      const changed = Object.values(schemes).some((tokens) => Object.keys(tokens).length);
      const others = !same(Object.keys(schemes).sort(), Object.keys(record(known)).sort());
      if (changed || others) out[name] = schemes;
    } else if (name === "tokens" || name === "looks") {
      const changed = { ...differing(value, known), ...(name === "tokens" ? over[""] : {}) };
      if (Object.keys(changed).length) out[name] = changed;
    } else if (!same(value, known)) out[name] = value;
  }
  return out;
}

/** The package's own sheet for another key, its addresses followed from `path` to the root. */
export function forkThemeCss(css: string, key: string, newKey: string, path: string): string {
  const folder = path.split("/").slice(0, -1);
  const renamed = css.replace(
    new RegExp(`\\.theme-key-${key}(?![\\w-])`, "g"),
    `.theme-key-${newKey}`
  );
  if (!folder.length) return renamed;
  return renamed.replace(/url\(\s*(["']?)([^"')]+)\1\s*\)/g, (match, _quote, address: string) => {
    if (/^(?:#|\/|[a-z]+:)/i.test(address)) return match;
    const parts = [...folder];
    for (const part of address.trim().split("/"))
      if (part === "..") parts.pop();
      else if (part !== ".") parts.push(part);
    return `url("${parts.join("/")}")`;
  });
}
