/**
 * Admin API of the checkout layout builder ("Appearance" → "Checkout").
 *
 * Every request of the library and the editor goes through this module, so
 * the panel never builds these paths itself. The envelope is `{ok, …}`;
 * failures are thrown as the server's error body (see `unwrap`).
 */
import type { components } from "$lib/api/openapi.generated";
import type { CheckoutLayout, LocalizedText } from "$lib/checkout/layout";
import { builtApiPath, unwrap, type ApiClient } from "$lib/webapp/publicApi";

export type AdminApi = ApiClient["api"];
type ApiItem = components["schemas"]["CheckoutLayoutItem"];

/** A template as the editor works with it: the contract shape of `layout.ts`. */
export type CheckoutLayoutItem = Omit<ApiItem, "layout" | "name"> & {
  name: LocalizedText;
  layout: CheckoutLayout;
};

export type CheckoutLayoutList = {
  active_key: string | null;
  layouts: CheckoutLayoutItem[];
};

export type CheckoutPicture = components["schemas"]["CheckoutPicture"];
export type CheckoutPictureTemplate = components["schemas"]["CheckoutPictureTemplate"];
export type CheckoutLayoutAsset = components["schemas"]["CheckoutLayoutAssetOut"];

/** A 400 from the server: `error` is a code, `path` points at the field (`blocks.2.view`). */
export type CheckoutLayoutApiError = {
  ok: false;
  error: string;
  path?: string;
  field?: string;
  message?: string;
  detail?: { path?: string; message?: string } | string;
};

// The server may spell "not set" as null; the contract type leaves such fields out.
function withoutNulls<T>(value: unknown): T {
  return JSON.parse(JSON.stringify(value, (_key, item) => (item === null ? undefined : item)));
}

function itemFromApi(item: ApiItem): CheckoutLayoutItem {
  return {
    ...item,
    name: withoutNulls<LocalizedText>(item.name),
    layout: withoutNulls<CheckoutLayout>(item.layout),
  };
}

function layoutPath(key: string) {
  return builtApiPath<"/api/admin/checkout-layouts/{key}">(
    `/admin/checkout-layouts/${encodeURIComponent(key)}`
  );
}

export async function listCheckoutLayouts(api: AdminApi): Promise<CheckoutLayoutList> {
  const result = unwrap(await api("/admin/checkout-layouts"));
  return { active_key: result.active_key, layouts: result.layouts.map(itemFromApi) };
}

/** Copies any layout (built-in or stored) under a new unique key. */
export async function copyCheckoutLayout(
  api: AdminApi,
  basedOn: string,
  name: LocalizedText
): Promise<CheckoutLayoutItem> {
  const body: components["schemas"]["CheckoutLayoutCopyBody"] = {
    based_on: basedOn,
    name: withoutNulls<Record<string, string>>(name),
  };
  const result = unwrap(
    await api("/admin/checkout-layouts", { method: "POST" as const, body: JSON.stringify(body) })
  );
  return itemFromApi(result.item);
}

export async function saveCheckoutLayout(
  api: AdminApi,
  key: string,
  layout: CheckoutLayout,
  /** The owner agreed to lose what this version could not read. */
  { replaceUnread = false } = {}
): Promise<CheckoutLayoutItem> {
  const body = { layout, ...(replaceUnread ? { replace_unread: true } : {}) };
  const result = unwrap(
    await api(layoutPath(key), { method: "PUT" as const, body: JSON.stringify(body) })
  );
  return itemFromApi(result.item);
}

export async function deleteCheckoutLayout(api: AdminApi, key: string): Promise<void> {
  unwrap(await api(layoutPath(key), { method: "DELETE" as const }));
}

/**
 * Saves the changes made to a built-in template as a new template of the shop's own:
 * built-ins are never changed. A copy the server would not take is not left behind.
 */
export async function saveAsOwnCheckoutLayout(
  api: AdminApi,
  basedOn: string,
  layout: CheckoutLayout,
  name: LocalizedText
): Promise<CheckoutLayoutItem> {
  const created = await copyCheckoutLayout(api, basedOn, name);
  try {
    // The library tells an own version of a built-in by its base.
    const own = { ...layout, key: created.key, name, based_on: basedOn };
    return await saveCheckoutLayout(api, created.key, own);
  } catch (cause) {
    await deleteCheckoutLayout(api, created.key).catch(() => undefined);
    throw cause;
  }
}

/** `null` returns the shop to the classic checkout. */
export async function activateCheckoutLayout(
  api: AdminApi,
  key: string | null
): Promise<string | null> {
  const body: components["schemas"]["CheckoutLayoutActiveBody"] = { key };
  const result = unwrap(
    await api(
      builtApiPath<"/api/admin/checkout-layouts/active">("/admin/checkout-layouts/active"),
      {
        method: "PUT" as const,
        body: JSON.stringify(body),
      }
    )
  );
  return result.active_key;
}

export async function importCheckoutLayout(
  api: AdminApi,
  layout: Record<string, unknown>
): Promise<{ item: CheckoutLayoutItem; missingPictures: number }> {
  const result = unwrap(
    await api("/admin/checkout-layouts/import", {
      method: "POST" as const,
      body: JSON.stringify({ layout }),
    })
  );
  // A file names its pictures, it does not hold them: this shop may have none of them.
  return { item: itemFromApi(result.item), missingPictures: result.missing_pictures };
}

export const CHECKOUT_ASSET_ACCEPT = "image/png,image/jpeg,image/webp,image/svg+xml";
export const CHECKOUT_ASSET_MAX_BYTES = 300 * 1024;

export async function uploadCheckoutLayoutAsset(
  api: AdminApi,
  file: File
): Promise<CheckoutLayoutAsset> {
  const data = new FormData();
  data.append("file", file);
  const result = unwrap(
    await api("/admin/checkout-layouts/assets", { method: "POST" as const, body: data })
  );
  return { url: result.url, sha256: result.sha256 };
}

export async function listCheckoutPictures(api: AdminApi): Promise<CheckoutPicture[]> {
  return unwrap(await api("/admin/checkout-layouts/assets")).pictures;
}

/**
 * Deletes an uploaded picture. `confirmed` are the templates that may lose it: while any
 * other shows it, the server refuses and names them all (`picturePlaces`).
 */
export async function deleteCheckoutPicture(
  api: AdminApi,
  picture: CheckoutPicture,
  confirmed: readonly string[]
): Promise<void> {
  const query = confirmed.length
    ? `?${new URLSearchParams({ confirmed: confirmed.join(",") })}`
    : "";
  const path = builtApiPath<"/api/admin/checkout-layouts/assets/{sha256}">(
    `/admin/checkout-layouts/assets/${picture.sha256}${query}`
  );
  try {
    unwrap(await api(path, { method: "DELETE" as const }));
  } catch (cause) {
    // Another administrator was faster: it is gone, as asked.
    if (checkoutLayoutErrorCode(cause) !== "checkout_picture_not_found") throw cause;
  }
}

/** The templates a refused deletion names, or null for any other failure. */
export function picturePlaces(cause: unknown): CheckoutPictureTemplate[] | null {
  if (checkoutLayoutErrorCode(cause) !== "checkout_picture_in_use") return null;
  return (cause as components["schemas"]["CheckoutPictureInUseOut"]).used_in || [];
}

/** The error code of a failed call, or "" when the failure was not an API answer. */
export function checkoutLayoutErrorCode(cause: unknown): string {
  return cause && typeof cause === "object" && "error" in cause && typeof cause.error === "string"
    ? cause.error
    : "";
}

/**
 * The field path of a validation error (`checkout_layout_invalid`), if the server sent
 * one. A field its schema refuses is named from the request body (`layout.blocks.2`),
 * the rules of a whole template name it from the template: both are the same field.
 */
export function checkoutLayoutErrorPath(cause: unknown): string {
  if (!cause || typeof cause !== "object") return "";
  const body = cause as Partial<CheckoutLayoutApiError>;
  const detail = typeof body.detail === "object" && body.detail ? body.detail.path : "";
  return String(body.path || body.field || detail || "").replace(/^layout\./, "");
}
