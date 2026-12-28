import {
  CHECKOUT_SCENARIO_BLOCKS,
  CHECKOUT_SCREEN_OWN_BLOCKS,
  REQUIRED_CHECKOUT_BLOCKS,
  type CheckoutBlock,
  type CheckoutLayout,
  type CheckoutScenario,
  type CheckoutScenarioOverride,
  type LocalizedText,
} from "$lib/checkout/layout";
import {
  checkoutBlockViews,
  isClassicCheckoutLayout,
  requiredBlocksFor,
  withScreenBlocks,
} from "$lib/checkout/resolve";
import {
  CHECKOUT_NAME_LIMIT,
  withClassicSettings,
  type ClassicSettings,
} from "$lib/admin/checkoutLayoutEditor";
import { PICTURE_MAX_BYTES } from "$lib/appearance/media/limits";
import { uploadedPictures, withoutPictures } from "$lib/admin/checkoutPictureFields";
import { BUILTIN_CHECKOUT_LAYOUT_KEYS, builtinCheckoutLayout } from "$lib/checkout/builtins";
import ru from "../../../../../locales/ru.json";
import en from "../../../../../locales/en.json";
import { DEV_MOCK } from "../previewMock/devMock";
import { demoSettingsChanges, demoTariffs } from "./state";
import { jsonBody } from "../demoMockRuntime";
import {
  DraftError,
  draftErrorPath,
  mergeCheckoutDraft,
  readCheckoutDraft,
} from "./checkoutLayoutDraft";

/**
 * Demo of the admin checkout layout API. Built-ins are generated from the
 * backend (`scripts/export_checkout_builtins.py`); copies live in this
 * browser's storage.
 */

type Item = {
  key: string;
  name: LocalizedText;
  builtin: boolean;
  based_on: string | null;
  updated_at: string | null;
  layout: CheckoutLayout;
  state?: "ok" | "partial" | "broken";
  /** `theme:<key>/<file>` for a template a theme brought. */
  origin?: string | null;
};
type Stored = { active_key: string | null; items: Item[] };

const STORAGE_KEY = "minishop-demo-checkout-layouts-v1";
const BASE_PATH = "/admin/checkout-layouts";
// Required on one screen only and added to its list when missing, never asked for.
const ADDED = new Set(Object.values(CHECKOUT_SCREEN_OWN_BLOCKS).map((own) => own.blocks.at(-1)));
const REPEATABLE = new Set(["text", "divider"]);
const RESERVED = new Set(["active", "import", "assets", "new"]);

// The server's resolved built-ins, generated from the backend (single source).
const BUILTINS: CheckoutLayout[] = BUILTIN_CHECKOUT_LAYOUT_KEYS.map(
  (key) => builtinCheckoutLayout(key) as CheckoutLayout
);

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function demoText(key: keyof typeof ru & keyof typeof en): LocalizedText {
  return { ru: ru[key], en: en[key] };
}

function demoCopy(): Item {
  const showcase = clone(BUILTINS[3]);
  const name = demoText("admin_checkout_layout_demo_name");
  return {
    key: "my-showcase",
    name,
    builtin: false,
    based_on: "showcase",
    updated_at: "2026-12-11T06:00:00Z",
    layout: {
      ...showcase,
      key: "my-showcase",
      name,
      based_on: "showcase",
      window: { phone: "sheet", desktop: "center" },
      tariffs: {
        standard: {
          accent: "#19e68c",
          label: demoText("admin_checkout_layout_demo_popular"),
          corner: "S",
        },
        plus: { accent: "#5aa9ff", corner: "P" },
        premium: { accent: "#b18cff", label: demoText("admin_checkout_layout_demo_all_locations") },
        family: { accent: "#f5a524", corner: "F" },
      },
    },
  };
}

function read(): Stored {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) return JSON.parse(raw) as Stored;
  } catch {
    // A broken demo entry falls back to the seed below.
  }
  return { active_key: null, items: [demoCopy()] };
}

function write(state: Stored): void {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
}

function builtinItem(layout: CheckoutLayout): Item {
  return {
    key: layout.key,
    name: layout.name,
    builtin: true,
    origin: null,
    based_on: null,
    updated_at: null,
    layout: clone(layout),
  };
}

function allItems(state: Stored): Item[] {
  // As the server: classic is drawn with the store settings its editor changes.
  const settings: ClassicSettings = {
    methodsMode:
      DEV_MOCK.data.settings?.payment_methods_display_mode === "buttons" ? "buttons" : "dropdown",
    addonsExpanded: DEV_MOCK.config.checkoutAddonEditorExpandedByDefault === true,
    valueAnimation: DEV_MOCK.config.checkoutAddonValueAnimationEnabled !== false,
  };
  const builtins = BUILTINS.map((layout) =>
    builtinItem(isClassicCheckoutLayout(layout) ? withClassicSettings(layout, settings) : layout)
  );
  return [...builtins, ...state.items];
}

/** How much of a stored template is read; a demo one is whole unless a test says otherwise. */
const readingOf = (item: Item) => item.state || "ok";

/** Pictures named in a file that the demo, having no uploads of other shops, lacks. */
function missingPictures({ tariffs, picture, scenarios }: CheckoutLayout): number {
  const pictures = [
    picture,
    ...Object.values(tariffs || {}).map((look) => look.image),
    ...Object.values(scenarios || {}).map((screen) => screen?.picture),
  ];
  return new Set(pictures.filter((url) => url?.startsWith("/api/checkout-layouts/assets/"))).size;
}

function invalid(path: string, message: string) {
  return { ok: false as const, error: "checkout_layout_invalid", path, message };
}

/**
 * A screen's own list, or the template's (`null`), which is purchase's. A screen's list
 * may hold blocks of other screens: they are dropped later.
 */
function checkBlocks(blocks: CheckoutBlock[], path: string, screen: CheckoutScenario | null) {
  const required = screen ? requiredBlocksFor(screen) : REQUIRED_CHECKOUT_BLOCKS;
  const seen = new Set<string>();
  for (const [index, block] of blocks.entries()) {
    if (screen && !CHECKOUT_SCENARIO_BLOCKS[screen].includes(block.type)) continue;
    if (seen.has(block.type) && !REPEATABLE.has(block.type))
      return invalid(`${path}.${index}.type`, "duplicate block");
    seen.add(block.type);
    const drawn = checkoutBlockViews(block.type, screen || "first_purchase");
    if (block.view && !drawn.includes(block.view))
      return invalid(`${path}.${index}.view`, "this view works only on another screen");
  }
  const missing = required.find((type) => !seen.has(type) && !ADDED.has(type));
  return missing ? invalid(path, `required block ${missing} is missing`) : null;
}

/** The rules of a whole template, after its fields were read one by one. */
function validate(layout: CheckoutLayout) {
  const own = checkBlocks(layout.blocks, "blocks", null);
  if (own) return own;
  // As the server: a screen's own list keeps only what the screen can show and must
  // hold that screen's payment blocks; the ones of that screen alone are added.
  const screens = Object.entries(layout.scenarios) as [
    CheckoutScenario,
    CheckoutScenarioOverride,
  ][];
  for (const [scenario, { blocks }] of screens) {
    const error = blocks && checkBlocks(blocks, `scenarios.${scenario}.blocks`, scenario);
    if (error) return error;
  }
  for (const [scenario, override] of screens) {
    if (!override.blocks) continue;
    const allowed = CHECKOUT_SCENARIO_BLOCKS[scenario];
    override.blocks = withScreenBlocks(
      override.blocks.filter((block) => allowed.includes(block.type)),
      scenario
    );
  }
  return null;
}

/**
 * The template of a request over its base: a built-in, or a stored one whose own
 * built-in it then follows. A save that names no base keeps the one it had.
 */
function resolveDraft(body: Record<string, unknown>, state: Stored, own?: Item) {
  try {
    const draft = readCheckoutDraft(body);
    const named = Object.hasOwn(body.layout as object, "based_on");
    const basedOn = (named ? draft.based_on : own?.based_on) || null;
    const builtin = BUILTINS.find((layout) => layout.key === (basedOn || "classic"));
    const stored = builtin ? null : state.items.find((item) => item.key === basedOn);
    if (stored && stored.key === own?.key)
      return invalid("based_on", "a layout cannot be based on itself");
    const base = builtin || stored?.layout;
    if (!base) return invalid("based_on", "unknown base layout");
    // A stored base hands down the light it has; only a built-in one may have got it later.
    if (stored) draft.backdrop ??= stored.layout.backdrop || "none";
    const layout = mergeCheckoutDraft(clone(base), draft);
    const name = draft.name;
    const root = stored ? stored.based_on || "classic" : basedOn;
    return validate(layout) || { ok: true as const, layout, name, based_on: root };
  } catch (error) {
    if (error instanceof DraftError) return invalid(draftErrorPath(error), error.message);
    throw error;
  }
}

function uniqueKey(base: string, state: Stored): string {
  const taken = new Set([...allItems(state).map((item) => item.key), ...RESERVED]);
  const stem =
    base
      .toLowerCase()
      .replace(/[^a-z0-9_-]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 32) || "layout";
  let key = stem;
  for (let index = 2; taken.has(key); index += 1) key = `${stem}-${index}`;
  return key;
}

function store(
  state: Stored,
  layout: CheckoutLayout,
  basedOn: string | null,
  name: LocalizedText,
  suggestedKey?: string
) {
  const key = uniqueKey(suggestedKey || String(layout.key || basedOn || "layout") + "-copy", state);
  const item: Item = {
    key,
    name,
    builtin: false,
    origin: null,
    based_on: basedOn,
    updated_at: new Date().toISOString(),
    layout: { ...clone(layout), key, name, based_on: basedOn },
  };
  write({ ...state, items: [...state.items, item] });
  return { ok: true, item: { ...item, state: "ok" } };
}

/** The active template as the Mini App would receive it, or null for classic. */
export function demoActiveCheckoutLayout(): CheckoutLayout | null {
  const state = read();
  const item = allItems(state).find((entry) => entry.key === state.active_key);
  return item && item.key !== "classic" ? clone(item.layout) : null;
}

/** An upload of the demo: its address holds the file itself. */
type Picture = {
  url: string;
  sha256: string;
  content_type: string;
  size: number;
  created_at: string;
};
const PICTURES_KEY = "minishop-demo-checkout-pictures-v1";

function readPictures(): Picture[] {
  try {
    return JSON.parse(localStorage.getItem(PICTURES_KEY) || "[]") as Picture[];
  } catch {
    return [];
  }
}

/** An uploaded picture as an address of its own: the demo has nowhere to send it. */
export function fileDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}

async function uploadedAsset(options: RequestInit) {
  const file = options.body instanceof FormData ? options.body.get("file") : null;
  if (!(file instanceof File)) return { ok: false, error: "checkout_asset_invalid" };
  if (file.size > PICTURE_MAX_BYTES) return { ok: false, error: "checkout_asset_too_large" };
  try {
    const url = await fileDataUrl(file);
    const image = new Image();
    image.src = url;
    await image.decode();
    const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
    const sha256 = [...new Uint8Array(digest)]
      .map((byte) => byte.toString(16).padStart(2, "0"))
      .join("");
    const others = readPictures().filter((item) => item.sha256 !== sha256);
    const picture: Picture = {
      url,
      sha256,
      content_type: file.type,
      size: file.size,
      created_at: new Date().toISOString(),
    };
    localStorage.setItem(PICTURES_KEY, JSON.stringify([picture, ...others]));
    return { ok: true, url, sha256 };
  } catch {
    return { ok: false, error: "checkout_asset_invalid" };
  }
}

type PictureTheme = {
  key: string;
  name: Record<string, string>;
  place: "current" | "draft" | "revision";
};
type PictureTariff = { key: string; name: Record<string, string> };
const themeUses: ((url: string) => PictureTheme[])[] = [];

/** The demo's theme library names its pictures here (`themePackages.ts`), as the server's registry. */
export function addDemoThemePictureUses(find: (url: string) => PictureTheme[]): void {
  themeUses.push(find);
}

function pictureThemes(url: string): PictureTheme[] {
  return themeUses.flatMap((find) => find(url));
}

function pictureTariffs(url: string): PictureTariff[] {
  const tariffs = (demoTariffs().tariffs || []) as {
    key: string;
    names?: Record<string, string>;
    appearance?: { picture?: string };
  }[];
  return tariffs
    .filter((tariff) => tariff.appearance?.picture === url)
    .map((tariff) => ({ key: tariff.key, name: tariff.names || {} }));
}

/** The payment buttons whose saved icon is the picture (`payment_uses` of the server). */
function picturePayments(url: string): PictureTariff[] {
  return [...demoSettingsChanges].flatMap(([key, change]) => {
    const id = /^PAYMENT_(.+)_WEBAPP_ICON$/.exec(key)?.[1]?.toLowerCase();
    if (!id || change.deleted || change.value !== url) return [];
    const name = String(
      DEV_MOCK.data.payment_methods.find((method) => method.id === id)?.name || id
    );
    return [{ key: id, name: { ru: name, en: name } }];
  });
}

function picturePlaces(url: string, state: Stored) {
  return state.items
    .filter((item) => uploadedPictures(item.layout).has(url))
    .map(({ key, name }) => ({ key, name, active: state.active_key === key }));
}

/** As the server: one in use goes only when every template that shows it is confirmed. */
function deletedPicture(sha256: string, query: URLSearchParams, state: Stored) {
  const pictures = readPictures();
  const picture = pictures.find((item) => item.sha256 === sha256);
  if (!picture) return { ok: false, error: "checkout_picture_not_found" };
  // A theme, its draft, a tariff or a payment button keeps it; an older revision of a theme does not.
  const themes = pictureThemes(picture.url).filter((use) => use.place !== "revision");
  const tariffs = pictureTariffs(picture.url);
  const payments = picturePayments(picture.url);
  if (themes.length || tariffs.length || payments.length)
    return { ok: false, error: "checkout_picture_blocked", themes, tariffs, payments };
  const used = picturePlaces(picture.url, state);
  const confirmed = (query.get("confirmed") || "").split(",");
  if (used.some(({ key }) => !confirmed.includes(key)))
    return { ok: false, error: "checkout_picture_in_use", used_in: used };
  const gone = new Set([picture.url]);
  write({
    ...state,
    items: state.items.map((item) => ({ ...item, layout: withoutPictures(item.layout, gone) })),
  });
  localStorage.setItem(PICTURES_KEY, JSON.stringify(pictures.filter((item) => item !== picture)));
  return { ok: true };
}

/** Undefined when the path is not a checkout layout route; the upload answers asynchronously. */
export function checkoutLayoutsResponse(path: string, options: RequestInit, query = ""): unknown {
  if (path !== BASE_PATH && !path.startsWith(BASE_PATH + "/")) return undefined;
  const method = String(options.method || "GET").toUpperCase();
  const state = read();
  if (path === BASE_PATH && method === "GET") {
    return {
      ok: true,
      active_key: state.active_key,
      layouts: allItems(state).map((item) => ({ ...item, state: readingOf(item) })),
    };
  }
  if (path === BASE_PATH && method === "POST") {
    const body = jsonBody(options);
    const source = allItems(state).find((item) => item.key === body.based_on);
    if (!source) return invalid("based_on", "unknown base layout");
    const name = (body.name as LocalizedText) || source.name;
    const long = Object.keys(name).find(
      (lang) => [...(name[lang] || "")].length > CHECKOUT_NAME_LIMIT
    );
    if (long) return invalid(`name.${long}`, "the name is too long");
    // A copy of a copy follows the same built-in: it must outlive the one it came from.
    const root = source.builtin ? source.key : source.based_on || "classic";
    return store(state, source.layout, root, name);
  }
  if (path === `${BASE_PATH}/assets` && method === "GET") {
    const pictures = readPictures();
    return {
      ok: true,
      pictures: pictures.map((item) => ({
        ...item,
        used_in: picturePlaces(item.url, state),
        themes: pictureThemes(item.url),
        tariffs: pictureTariffs(item.url),
        payments: picturePayments(item.url),
      })),
    };
  }
  if (path === `${BASE_PATH}/assets`) return uploadedAsset(options);
  if (path.startsWith(`${BASE_PATH}/assets/`))
    return deletedPicture(path.split("/").at(-1)!, new URLSearchParams(query), state);
  if (path === `${BASE_PATH}/active`) {
    const key = jsonBody(options).key as string | null;
    if (key && !allItems(state).some((item) => item.key === key))
      return { ok: false, error: "checkout_layout_not_found" };
    write({ ...state, active_key: key === "classic" ? null : key });
    return { ok: true, active_key: key === "classic" ? null : key };
  }
  if (path === `${BASE_PATH}/import`) {
    const draft = resolveDraft(jsonBody(options), state);
    if (!draft.ok) return draft;
    const base = BUILTINS.find((item) => item.key === draft.based_on) || BUILTINS[0];
    const name = draft.name && Object.keys(draft.name).length ? draft.name : base.name;
    const stored = store(state, draft.layout, draft.based_on, name, draft.layout.key);
    return { ...stored, missing_pictures: missingPictures(draft.layout) };
  }
  const key = decodeURIComponent(path.slice(BASE_PATH.length + 1));
  if (BUILTINS.some((item) => item.key === key))
    return { ok: false, error: "checkout_layout_builtin" };
  const existing = state.items.find((item) => item.key === key);
  if (!existing) return { ok: false, error: "checkout_layout_not_found" };
  if (method === "DELETE") {
    write({
      active_key: state.active_key === key ? null : state.active_key,
      items: state.items.filter((item) => item.key !== key),
    });
    return { ok: true };
  }
  const body = jsonBody(options);
  if (readingOf(existing) !== "ok" && body.replace_unread !== true)
    return { ok: false, error: "checkout_layout_partly_read" };
  const draft = resolveDraft(body, state, existing);
  if (!draft.ok) return draft;
  const name = draft.name ?? existing.name;
  const { state: _state, ...whole } = existing;
  const item: Item = {
    ...whole,
    name,
    based_on: draft.based_on,
    updated_at: new Date().toISOString(),
    layout: { ...draft.layout, key, name, based_on: draft.based_on },
  };
  write({ ...state, items: state.items.map((entry) => (entry.key === key ? item : entry)) });
  return { ok: true, item: { ...item, state: "ok" } };
}
