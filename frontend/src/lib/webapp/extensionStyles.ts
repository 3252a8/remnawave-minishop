/**
 * Stylesheets of customer plugin views, shared by the whole document.
 *
 * A plugin usually fills several slots (home, bonuses, device cards), and Core
 * unmounts and mounts those slots on every section change. Giving each slot its
 * own `<link>` and removing it on unmount meant the stylesheet was fetched and
 * parsed again on each visit, and the plugin's markup was painted unstyled until
 * it arrived. One `<link>` per stylesheet stays in the document while any slot
 * uses it and after the last slot leaves, so a returning slot is styled in its
 * first frame. Stylesheets of plugin versions that are no longer active are
 * dropped by `pruneExtensionStyles`, and a failing view may drop its own.
 */

import { retryPluginStyle, watchPluginStyle } from "../pluginStyles";

type Entry = { link: HTMLLinkElement; users: number; retired: boolean };

const entries = new Map<string, Entry>();

/** Keeps the stylesheets in the document; the returned function releases them. */
export function retainExtensionStyles(hrefs: readonly string[]): (drop?: boolean) => void {
  const owned = [...new Set(hrefs)];
  for (const href of owned) {
    const entry = entries.get(href);
    if (entry) {
      retryPluginStyle(entry.link);
      entry.users += 1;
      continue;
    }
    const link = document.createElement("link");
    watchPluginStyle(link);
    link.rel = "stylesheet";
    link.href = href;
    link.dataset.extensionStyle = "";
    document.head.appendChild(link);
    entries.set(href, { link, users: 1, retired: false });
  }
  let released = false;
  return (drop = false) => {
    if (released) return;
    released = true;
    for (const href of owned) {
      const entry = entries.get(href);
      if (!entry) continue;
      entry.users = Math.max(0, entry.users - 1);
      if ((drop || entry.retired) && entry.users === 0) {
        entry.link.remove();
        entries.delete(href);
      }
    }
  };
}

/** Retires stylesheets outside the current list, removing them after the last view unmounts. */
export function pruneExtensionStyles(active: Iterable<string>): void {
  const keep = new Set(active);
  for (const [href, entry] of entries) {
    entry.retired = !keep.has(href);
    if (!entry.retired) retryPluginStyle(entry.link);
    if (entry.users > 0 || !entry.retired) continue;
    entry.link.remove();
    entries.delete(href);
  }
}
