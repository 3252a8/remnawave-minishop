import { SvelteMap } from "svelte/reactivity";

/**
 * Style sheets of themes the documentation demo installed from a ZIP.
 *
 * The demo has no server to serve a package's sheet, and a `blob:` address dies with the
 * document that made it: the admin page that installed the theme is gone once the
 * preview opens in its own tab. So the demo keeps the sheet's text (the package's
 * pictures and fonts inlined) in IndexedDB under an id, and the catalog names it
 * `demo-sheet:<id>`. The page that draws the theme reads the text and makes its own
 * `blob:` address. The server never gives such a name.
 */
export const DEMO_SHEET_PREFIX = "demo-sheet:";

const DB_NAME = "minishop-demo-theme-sheets";
const STORE = "sheets";

/** Addresses made in this document, by id; reading one inside `$derived` tracks it. */
const hrefs = new SvelteMap<string, string>();
const reads = new Map<string, Promise<void>>();

function database(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, 1);
    request.onupgradeneeded = () => request.result.createObjectStore(STORE);
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error ?? new Error("indexeddb_unavailable"));
  });
}

function done(transaction: IDBTransaction): Promise<void> {
  return new Promise((resolve, reject) => {
    transaction.oncomplete = () => resolve();
    transaction.onerror = () => reject(transaction.error ?? new Error("indexeddb_failed"));
    transaction.onabort = () => reject(transaction.error ?? new Error("indexeddb_aborted"));
  });
}

function blobHref(text: string): string {
  return URL.createObjectURL(new Blob([text], { type: "text/css" }));
}

/** A short, stable fingerprint of the sheet: a new version of a package gets a new id. */
export function demoSheetId(themeKey: string, text: string): string {
  let hash = 0x811c9dc5;
  for (let index = 0; index < text.length; index++) {
    hash ^= text.charCodeAt(index);
    hash = Math.imul(hash, 0x01000193);
  }
  return `${themeKey}.${(hash >>> 0).toString(36)}.${text.length.toString(36)}`;
}

/**
 * Keep a sheet for later pages. This document can draw it at once; the promise settles
 * once other pages can read it (or storage turned out unavailable: then only this one can).
 * Older sheets of the same theme are dropped.
 */
export async function storeDemoThemeSheet(themeKey: string, text: string): Promise<string> {
  const id = demoSheetId(themeKey, text);
  if (!hrefs.has(id)) hrefs.set(id, blobHref(text));
  try {
    const db = await database();
    try {
      const transaction = db.transaction(STORE, "readwrite");
      const store = transaction.objectStore(STORE);
      const keys = store.getAllKeys();
      keys.onsuccess = () => {
        for (const key of keys.result) {
          if (typeof key === "string" && key.startsWith(themeKey + ".") && key !== id)
            store.delete(key);
        }
      };
      store.put(text, id);
      await done(transaction);
    } finally {
      db.close();
    }
  } catch {
    // A strict frame or a private window may refuse storage: this page still draws it.
  }
  return id;
}

async function readSheet(id: string): Promise<void> {
  try {
    const db = await database();
    try {
      const transaction = db.transaction(STORE, "readonly");
      const request = transaction.objectStore(STORE).get(id);
      await done(transaction);
      const text: unknown = request.result;
      if (typeof text === "string" && !hrefs.has(id)) hrefs.set(id, blobHref(text));
    } finally {
      db.close();
    }
  } catch {
    // Without storage the theme draws by its tokens, as before the sheet was kept.
  }
}

/**
 * The address of a kept sheet in this document, or "" until it has been read: the read
 * starts on the first call, and a caller inside `$derived` is redrawn when it lands.
 */
export function demoThemeSheetHref(name: string): string {
  if (!name.startsWith(DEMO_SHEET_PREFIX)) return "";
  const id = name.slice(DEMO_SHEET_PREFIX.length);
  const known = hrefs.get(id);
  if (known) return known;
  if (typeof indexedDB !== "undefined" && !reads.has(id)) reads.set(id, readSheet(id));
  return "";
}
