import type { MenuButtonView } from "$lib/webapp/types";
import { normalizeMessageButtonLink } from "./messageButtonTargets";

export const MAX_MENU_BUTTONS = 20;
export const DEFAULT_MENU_WEBAPP_ICON = "ExternalLink";
export const DEFAULT_MENU_TELEGRAM_EMOJI = "🔗";

const LEGACY_ICON_EMOJI: Record<string, string> = {
  CircleQuestionMark: "❓",
  ExternalLink: "🔗",
  Gift: "🎁",
  Globe2: "🌐",
  Home: "🏠",
  Info: "ℹ️",
  LifeBuoy: "🛟",
  MessageSquare: "💬",
  Send: "✈️",
  Shield: "🛡️",
  Star: "⭐",
  Users: "👥",
  Zap: "⚡",
};

const LEGACY_EMOJI_WEBAPP_ICON: Record<string, string> = {
  "❓": "CircleQuestionMark",
  "🔗": "ExternalLink",
  "🎁": "Gift",
  "🌐": "Globe2",
  "🏠": "Home",
  ℹ️: "Info",
  "🛟": "LifeBuoy",
  "📢": "Megaphone",
  "💬": "MessageSquare",
  "✈️": "Send",
  "🛡️": "Shield",
  "⭐": "Star",
  "👥": "Users",
  "⚡": "Zap",
};

export type MenuButtonKind = "external" | "telegram" | "webapp" | "page";

export type MenuButtonDraft = {
  id: string;
  kind: MenuButtonKind;
  target: string;
  platform?: string;
  app?: string;
  webapp_icon: string;
  telegram_emoji: string;
  labels: Record<string, string>;
  show_in_bot: boolean;
  show_in_telegram_webapp: boolean;
  show_in_browser: boolean;
};

export type MenuButtonsParseResult = {
  buttons: MenuButtonDraft[];
  invalid: boolean;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function normalizeLabels(value: unknown): Record<string, string> {
  if (!isRecord(value)) return {};
  return Object.fromEntries(
    Object.entries(value)
      .map(([language, label]) => [
        language.trim().toLowerCase().replaceAll("_", "-"),
        String(label || ""),
      ])
      .filter(([language]) => Boolean(language))
  );
}

function normalizeButton(value: unknown): MenuButtonDraft | null {
  if (!isRecord(value)) return null;
  const kind = String(value.kind || "external") as MenuButtonKind;
  if (!(["external", "telegram", "webapp", "page"] as string[]).includes(kind)) return null;
  const id = String(value.id || "").trim();
  if (!id) return null;
  const legacyIcon = String(value.icon || "").trim();
  const legacyIsIconName = /^[A-Za-z][A-Za-z0-9]*$/.test(legacyIcon);
  const legacyWebappVisibility =
    typeof value.show_in_webapp === "boolean" ? value.show_in_webapp : true;
  return {
    id,
    kind,
    target: String(value.target || ""),
    ...(typeof value.platform === "string" && value.platform.trim()
      ? { platform: value.platform.trim() }
      : {}),
    ...(typeof value.app === "string" && value.app.trim() ? { app: value.app.trim() } : {}),
    webapp_icon:
      typeof value.webapp_icon === "string"
        ? value.webapp_icon
        : LEGACY_EMOJI_WEBAPP_ICON[legacyIcon] || (legacyIsIconName ? legacyIcon : ""),
    telegram_emoji:
      typeof value.telegram_emoji === "string"
        ? value.telegram_emoji
        : LEGACY_ICON_EMOJI[legacyIcon] || (legacyIcon && !legacyIsIconName ? legacyIcon : ""),
    labels: normalizeLabels(value.labels),
    show_in_bot: typeof value.show_in_bot === "boolean" ? value.show_in_bot : true,
    show_in_telegram_webapp:
      typeof value.show_in_telegram_webapp === "boolean"
        ? value.show_in_telegram_webapp
        : legacyWebappVisibility,
    show_in_browser:
      typeof value.show_in_browser === "boolean" ? value.show_in_browser : legacyWebappVisibility,
  };
}

export function parseMenuButtonDrafts(value: unknown): MenuButtonsParseResult {
  const text = String(value || "").trim();
  if (!text) return { buttons: [], invalid: false };
  try {
    const payload: unknown = JSON.parse(text);
    if (!Array.isArray(payload)) return { buttons: [], invalid: true };
    const buttons = payload.map(normalizeButton);
    if (buttons.some((button) => button === null)) return { buttons: [], invalid: true };
    return { buttons: buttons as MenuButtonDraft[], invalid: false };
  } catch {
    return { buttons: [], invalid: true };
  }
}

export function serializeMenuButtonDrafts(buttons: MenuButtonDraft[]): string {
  return JSON.stringify(buttons, null, 2);
}

export function createMenuButtonDraft(languages: string[]): MenuButtonDraft {
  const randomId = globalThis.crypto?.randomUUID?.().replaceAll("-", "");
  const fallbackId = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 8)}`;
  return {
    id: `menu_${randomId || fallbackId}`,
    kind: "external",
    target: "",
    webapp_icon: DEFAULT_MENU_WEBAPP_ICON,
    telegram_emoji: DEFAULT_MENU_TELEGRAM_EMOJI,
    labels: Object.fromEntries(languages.map((language) => [language, ""])),
    show_in_bot: true,
    show_in_telegram_webapp: true,
    show_in_browser: true,
  };
}

export function reorderMenuButtonDrafts(
  buttons: MenuButtonDraft[],
  from: number,
  to: number
): MenuButtonDraft[] {
  const next = [...buttons];
  const [moved] = next.splice(from, 1);
  if (!moved) return buttons;
  next.splice(to, 0, moved);
  return next;
}

/** Where an own button may be shown: the choices of its «Show in». */
export type MenuButtonPlace = "bot" | "telegram" | "browser";

/** The button's words as the server picks them for a customer (`config/menu_buttons.py`). */
function shownLabel(button: MenuButtonDraft, language: string, fallback: string): string {
  const wanted = [language, fallback]
    .map((code) => code.trim().toLowerCase().replaceAll("_", "-"))
    .flatMap((code) => [code, code.split("-", 1)[0]]);
  const own = [...wanted, "en", "ru"].map((code) => button.labels[code]?.trim()).find(Boolean);
  return own || Object.values(button.labels).find((label) => label.trim()) || "";
}

/** Enough to show the button: the server leaves out of a draft what it would not save. */
export function menuButtonReady({ kind, target, labels }: MenuButtonDraft): boolean {
  if (!Object.values(labels).some((label) => label.trim())) return false;
  if (kind === "webapp") return Boolean(target.trim());
  return kind === "page"
    ? target.trim().startsWith("/")
    : Boolean(normalizeMessageButtonLink(target));
}

/** The own buttons as the cabinet gets them, without those that are not ready yet. */
export function cabinetMenuButtons(
  value: unknown,
  place: Exclude<MenuButtonPlace, "bot">,
  language: string,
  fallback: string
): MenuButtonView[] {
  const shown = place === "telegram" ? "show_in_telegram_webapp" : "show_in_browser";
  return parseMenuButtonDrafts(value)
    .buttons.filter((button) => button[shown] && menuButtonReady(button))
    .map((button) => ({
      id: button.id,
      kind: button.kind,
      target: button.target,
      icon: button.webapp_icon,
      show_in_telegram_webapp: button.show_in_telegram_webapp,
      show_in_browser: button.show_in_browser,
      label: shownLabel(button, language, fallback),
    }));
}
