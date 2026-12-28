/**
 * The media library's one window (`MediaLibraryDialog.svelte`) and what a place of an
 * editor asks of it: which tabs it takes, which files, what stands instead of a picture.
 * A tab or a file a place cannot take is shown dimmed with the reason, never hidden.
 */
import type { CheckoutPicture } from "$lib/admin/checkoutLayoutsApi";
import { builtinGlassName, builtinPictureName } from "$lib/appearance/art/pictures";
import { PICTURE_MAX_BYTES } from "$lib/appearance/media/limits";
import type { Translate } from "$lib/webapp/types";
import { layoutName, type CheckoutLabels } from "../checkout/checkoutLabels";

/** The tabs, always in this order. */
export const MEDIA_TABS = ["uploaded", "pictures", "figures", "objects"] as const;
export type MediaTab = (typeof MEDIA_TABS)[number];

/** What stands instead of a picture: «No picture», «As the tariff's», «Automatic». */
export type MediaStanding = { value: string; label: string; picture?: string };

export type MediaPlace = {
  /** The place, as the window's heading says it: «Background · dark scheme». */
  title: string;
  /** Where it is: «Theme «Night»». */
  within?: string;
  /** The tabs it takes; the others say why not (`reasons`). */
  tabs: readonly MediaTab[];
  reasons?: Partial<Record<MediaTab, string>>;
  /** The kinds of uploaded file it takes (`png`, `svg`, …); unset, all of them. */
  formats?: readonly string[];
  /** Why another kind does not fit here. */
  formatReason?: string;
  standing?: readonly MediaStanding[];
  /** The tab open first; unset, the one of the value or the first it takes. */
  start?: MediaTab;
  /** The place is the shop's logo: the logo itself is what stands, not a choice. */
  logo?: boolean;
};

const MIME: Record<string, string> = {
  png: "image/png",
  jpg: "image/jpeg",
  webp: "image/webp",
  svg: "image/svg+xml",
};

/** What a file field of the place takes (`accept`). */
export function acceptOf(place: MediaPlace): string | undefined {
  return place.formats
    ?.map((kind) => MIME[kind])
    .filter(Boolean)
    .join(",");
}

/** The kind of an uploaded file by its address: `png`, `jpg`, `webp`, `svg`, `gif`, `ico`. */
export function fileKind(url: string): string {
  // The demo keeps its uploads as the files themselves (`data:image/png;base64,…`).
  const inline = /^data:image\/([a-z0-9+.-]+)[;,]/i.exec(url);
  const match = inline ?? /\.([a-z0-9]+)(?:[?#].*)?$/i.exec(url);
  const kind = (match?.[1] || "").toLowerCase().replace("svg+xml", "svg").replace("x-icon", "ico");
  return kind === "jpeg" ? "jpg" : kind;
}

/** Why a place does not take a file from the computer, "" when it does. */
export function fileOff(at: Translate, place: MediaPlace, file: File): string {
  return place.formats && !place.formats.includes(fileKind(file.name))
    ? place.formatReason || at("media_off_format", { format: file.name.split(".").pop() })
    : "";
}

/** The tab a value is found in. */
export function tabOf(value: string): MediaTab {
  if (builtinPictureName(value)) return "pictures";
  const glass = builtinGlassName(value);
  if (glass) return ["ring", "phones", "coin", "gift"].includes(glass) ? "objects" : "figures";
  return "uploaded";
}

/** «Picture N» by the order of uploading: the number stays when another one comes. */
export function uploadedNumber(items: readonly CheckoutPicture[], url: string): number {
  const ordered = [...items].sort(
    (a, b) =>
      Date.parse(a.created_at) - Date.parse(b.created_at) || a.sha256.localeCompare(b.sha256)
  );
  return ordered.findIndex((item) => item.url === url) + 1;
}

/** The admin's language: its dictionary names it (`admin_media_language`). */
export const adminLanguage = (at: Translate) => at("media_language", {}, "en");

/** A name in the admin's language, else any. */
export function localName(
  names: Readonly<Record<string, string>> | undefined,
  key: string,
  language: string
) {
  return names?.[language] || names?.en || names?.ru || Object.values(names || {})[0] || key;
}

/** «PNG · 36 KB · uploaded 18.12.2026». */
export function pictureMeta(at: Translate, picture: CheckoutPicture): string {
  return at("media_meta", {
    format: fileKind(picture.url).toUpperCase(),
    size: Math.max(1, Math.round(picture.size / 1024)),
    date: new Date(picture.created_at).toLocaleDateString(),
  });
}

/** What the upload takes: «PNG, JPG, WebP or SVG, up to 300 KB». */
export function uploadLimits(at: Translate): string {
  return at("media_upload_limits", { size: Math.round(PICTURE_MAX_BYTES / 1024) });
}

/** Where a picture stands, for the window and the deletion. */
export type PictureUse = { kind: string; name: string; blocks: boolean; older: boolean };

export function pictureUses(
  at: Translate,
  labels: CheckoutLabels,
  picture: CheckoutPicture
): PictureUse[] {
  const language = adminLanguage(at);
  return [
    ...(picture.themes || []).map((theme) => ({
      kind: at(`media_use_theme_${theme.place}`),
      name: localName(theme.name, theme.key, language),
      blocks: theme.place !== "revision",
      older: theme.place === "revision",
    })),
    ...picture.used_in.map((template) => ({
      kind: at(template.active ? "media_use_template_active" : "media_use_template"),
      name: layoutName(labels, template.key, template.name, language),
      blocks: false,
      older: false,
    })),
    ...(picture.tariffs || []).map((tariff) => ({
      kind: at("media_use_tariff"),
      name: localName(tariff.name, tariff.key, language),
      blocks: true,
      older: false,
    })),
    ...(picture.payments || []).map((payment) => ({
      kind: at("media_use_payment"),
      name: localName(payment.name, payment.key, language),
      blocks: true,
      older: false,
    })),
  ];
}
