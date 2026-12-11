// Files the first screen will import, fetched as soon as their addresses are known,
// and the other screens' plugin modules once the browser is idle.
//
// Plugin views and the theme effect import their modules only after the screen
// that hosts them has rendered, although the startup prefetch already knows the
// addresses: on a live store the blocks and the theme script came 200–400 ms
// after the cabinet and moved it as they arrived. `modulepreload` and
// `preload as=style` only fetch: nothing runs before the host imports the
// module after its usual checks, and the import then takes the fetched copy.

import type { UserExtensionPlugin } from "./extensionHost";
import { canRunThemeEffects } from "./themeEffectsRecovery";
import { validEffectDescriptor, type ThemeEffectDescriptor } from "./themeEffectsRuntime";

export type StartupFiles = { modules: string[]; styles: string[] };

// Targets of older plugins that UserExtensions maps onto a screen.
const LEGACY_TARGETS: Record<string, string[]> = {
  home: ["user.subscription.actions"],
  settings: ["user.profile.actions"],
  install: ["user.install.blocks"],
};

// The same rule UserPluginHost applies before importing.
function ownFiles(plugin: UserExtensionPlugin): boolean {
  const prefix = `/api/extensions/assets/${plugin.id}/${plugin.digest}/`;
  return (
    plugin.entry.startsWith(prefix) && !plugin.styles?.some((path) => !path.startsWith(prefix))
  );
}

/** The modules and stylesheets of plugins with a view on `screen`. */
export function screenPluginFiles(
  plugins: readonly UserExtensionPlugin[],
  screen: string
): StartupFiles {
  const modules = new Set<string>();
  const styles = new Set<string>();
  for (const plugin of plugins) {
    const onScreen = (plugin.views || []).some((view) => {
      const target = String(view.target || "");
      return (
        target.startsWith(`user.${screen}.`) ||
        (LEGACY_TARGETS[screen] || []).includes(target) ||
        view.parent === screen
      );
    });
    if (!onScreen || !ownFiles(plugin)) continue;
    modules.add(plugin.entry);
    for (const path of plugin.styles || []) styles.add(path);
  }
  return { modules: [...modules], styles: [...styles] };
}

/**
 * The modules of every plugin in the list, for the screens opened later.
 *
 * A plugin's view on another screen imported its module only when that screen
 * opened, so the blocks came a round trip after the screen's own content (on a
 * live store the device card block arrived 40–240 ms after the device list and
 * moved it). Stylesheets are left out: a style preload that no page uses within
 * seconds is reported as a console warning, and the host loads them with the
 * view as before.
 */
export function pluginModules(plugins: readonly UserExtensionPlugin[]): StartupFiles {
  return {
    modules: [...new Set(plugins.filter(ownFiles).map((plugin) => plugin.entry))],
    styles: [],
  };
}

type Connection = { saveData?: boolean; effectiveType?: string };

/**
 * Preloads `files()` once the browser is idle, unless the user asked to save
 * data or the connection is too slow to spend on screens that may not open.
 */
export function preloadWhenIdle(files: () => StartupFiles): void {
  if (typeof window === "undefined") return;
  const connection = (navigator as Navigator & { connection?: Connection }).connection;
  if (connection?.saveData || /(^|-)2g$/.test(connection?.effectiveType || "")) return;
  const run = () => preloadStartupFiles(files());
  if (typeof window.requestIdleCallback === "function")
    window.requestIdleCallback(run, { timeout: 3000 });
  else window.setTimeout(run, 1500);
}

/** The theme effect's module and stylesheets, when the host will start it. */
export function themeEffectFiles(
  effect: ThemeEffectDescriptor | null | undefined,
  reducedMotion: boolean
): StartupFiles {
  if (
    !effect ||
    !validEffectDescriptor(effect) ||
    !canRunThemeEffects(effect.key, effect.digest, reducedMotion)
  )
    return { modules: [], styles: [] };
  return { modules: [effect.entry], styles: [...effect.styles] };
}

export function preloadStartupFiles({ modules, styles }: StartupFiles): void {
  if (typeof document === "undefined") return;
  const present = new Set(
    [...document.head.querySelectorAll("link[rel=modulepreload], link[rel=preload]")].map((link) =>
      link.getAttribute("href")
    )
  );
  const add = (href: string, style: boolean) => {
    if (present.has(href)) return;
    present.add(href);
    const link = document.createElement("link");
    link.rel = style ? "preload" : "modulepreload";
    if (style) link.as = "style";
    link.href = href;
    document.head.append(link);
  };
  for (const href of modules) add(href, false);
  for (const href of styles) add(href, true);
}
