import en from "../../../backend/bot/plugins/builtin/blacklist/locales/en.json";
import ru from "../../../backend/bot/plugins/builtin/blacklist/locales/ru.json";
import { ApiError } from "./api";
import type { Reason } from "./api";

const prefix = "admin_minishop_blacklist_";
type Key = keyof typeof en;
type Copy = Key extends `${typeof prefix}${infer Word}` ? Word : never;
type Values = Record<string, string | number>;
type HostTranslate = (key: string, values?: Values, fallback?: string) => string;
export type Translate = (copy: Copy, values?: Values) => string;

export interface HostSelectOptions {
  value: string;
  items: { value: string; label: string; disabled?: boolean }[];
  ariaLabel?: string;
  onChange?: (value: string) => void;
}

export interface HostControl {
  destroy(): void;
}

/** Core UI kit (`props.ui`); absent on hosts that predate it, so every use has a fallback. */
export interface HostUi {
  version: number;
  select?: (target: HTMLElement, options: HostSelectOptions) => HostControl;
  toast?: (message: string) => void;
}

export interface Props {
  currentLang?: string;
  at?: HostTranslate;
  ui?: HostUi;
  routePrefix?: string;
  active?: boolean;
  user?: { telegram_id?: number | string | null } | null;
  userDetail?: { user?: Props["user"] } | null;
  context?: { ticket?: { user?: Props["user"] } | null };
}

export interface View {
  update(props: Props): void;
  destroy(): void;
}

const dictionaries: Record<"ru" | "en", Record<Key, string>> = { en, ru };

export function language(props: Props): "ru" | "en" {
  const language = props.currentLang || document.documentElement.lang || "en";
  return language.toLowerCase().split("-")[0] === "ru" ? "ru" : "en";
}

export function translator(props: Props): Translate {
  const messages = dictionaries[language(props)];
  return (copy, values = {}) => {
    const key: Key = `${prefix}${copy}`;
    const fallback = messages[key].replace(/\{(\w+)\}/g, (match, name: string) =>
      String(values[name] ?? match)
    );
    const hostKey = key.slice("admin_".length);
    const translated = props.at?.(hostKey, values, fallback);
    return translated && translated !== hostKey && translated !== key ? translated : fallback;
  };
}

const settingErrors = [
  "invalid_sources",
  "invalid_refresh_hours",
  "invalid_display",
  "invalid_chat_id",
  "invalid_topic_id",
  "invalid_events",
  "chat_required",
] as const;
export type SettingError = (typeof settingErrors)[number];

export function settingError(error: unknown): SettingError | null {
  if (!(error instanceof ApiError)) return null;
  return settingErrors.find((code) => code === error.code) ?? null;
}

export function errorText(
  t: Translate,
  error: unknown,
  fallback: "request_failed" | "save_failed"
): string {
  if (error instanceof ApiError) {
    if (error.status === 401 || error.code === "csrf_failed") return t("session_expired");
    if (error.status === 403) return t("forbidden");
    const code = settingError(error);
    if (code) return t(code);
  }
  return t(fallback);
}

export function element<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  text?: string,
  className?: string
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

export function root(target: HTMLElement): HTMLElement {
  const node = element("section", undefined, "minishop-blacklist");
  target.append(node);
  return node;
}

/* Lucide outlines (ISC). Inline, because the plugin bundle cannot import host icons. */
const ICONS = {
  shieldX:
    '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m14.5 9.5-5 5"/><path d="m9.5 9.5 5 5"/>',
  shieldCheck:
    '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m9 12 2 2 4-4"/>',
  clock: '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
  unlink:
    '<path d="m18.84 12.25 1.72-1.71h-.02a5.004 5.004 0 0 0-.12-7.07 5.006 5.006 0 0 0-6.95 0l-1.72 1.71"/><path d="m5.17 11.75-1.71 1.71a5.004 5.004 0 0 0 .12 7.07 5.006 5.006 0 0 0 6.95 0l1.71-1.71"/><path d="M8 2v3"/><path d="M2 8h3"/><path d="M16 22v-3"/><path d="M22 16h-3"/>',
  alert:
    '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
  external: '<path d="M7 7h10v10"/><path d="M7 17 17 7"/>',
  searchX:
    '<path d="m13.5 8.5-5 5"/><path d="m8.5 8.5 5 5"/><circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
  eyeOff:
    '<path d="M10.733 5.076a10.744 10.744 0 0 1 11.205 6.575 1 1 0 0 1 0 .696 10.747 10.747 0 0 1-1.444 2.49"/><path d="M14.084 14.158a3 3 0 0 1-4.242-4.242"/><path d="M17.479 17.499a10.75 10.75 0 0 1-15.417-5.151 1 1 0 0 1 0-.696 10.75 10.75 0 0 1 4.446-5.143"/><path d="m2 2 20 20"/>',
  refresh: '<path d="M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  minus: '<path d="M5 12h14"/>',
  chevronLeft: '<path d="m15 18-6-6 6-6"/>',
  chevronRight: '<path d="m9 18 6-6-6-6"/>',
  arrowRight: '<path d="M5 12h14"/><path d="m12 5 7 7-7 7"/>',
  filters:
    '<path d="M10 5H3"/><path d="M12 19H3"/><path d="M14 3v4"/><path d="M16 17v4"/><path d="M21 12h-9"/><path d="M21 19h-5"/><path d="M21 5h-7"/><path d="M8 10v4"/><path d="M8 12H3"/>',
  close: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
} as const;
export type IconName = keyof typeof ICONS;

export function icon(name: IconName, size = 16, strokeWidth = 2): SVGSVGElement {
  const node = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  node.setAttribute("viewBox", "0 0 24 24");
  node.setAttribute("width", String(size));
  node.setAttribute("height", String(size));
  node.setAttribute("fill", "none");
  node.setAttribute("stroke", "currentColor");
  node.setAttribute("stroke-width", String(strokeWidth));
  node.setAttribute("stroke-linecap", "round");
  node.setAttribute("stroke-linejoin", "round");
  node.setAttribute("aria-hidden", "true");
  node.innerHTML = ICONS[name];
  return node;
}

type ButtonVariant = "default" | "primary" | "ghost";

/** A host `AdminButton` look: the admin stylesheet owns `.admin-btn` and its variants. */
export function button(
  text: string,
  action?: () => void,
  variant: ButtonVariant = "default",
  size: "md" | "sm" = "md"
): HTMLButtonElement {
  const node = element("button", undefined, "admin-btn");
  if (variant !== "default") node.classList.add(`admin-btn-${variant}`);
  if (size === "sm") node.classList.add("admin-btn-sm");
  node.type = "button";
  node.append(element("span", text));
  if (action) node.addEventListener("click", action);
  return node;
}

export function withIcon<T extends HTMLElement>(node: T, name: IconName, size = 14): T {
  node.prepend(icon(name, size));
  return node;
}

function plainClick(event: MouseEvent): boolean {
  return (
    event.button === 0 &&
    !event.defaultPrevented &&
    !event.altKey &&
    !event.ctrlKey &&
    !event.metaKey &&
    !event.shiftKey
  );
}

/** Same-tab admin link that lets the host router handle the navigation. */
export function adminLink(props: Props, path: string, text: string, className: string) {
  const prefix = (props.routePrefix ?? "").replace(/\/+$/u, "");
  const link = element("a", undefined, className);
  link.href = `${prefix}${path}`;
  link.append(element("span", text));
  link.addEventListener("click", (event) => {
    if (!plainClick(event) || typeof window === "undefined") return;
    event.preventDefault();
    window.history.pushState(null, "", link.href);
    window.dispatchEvent(new PopStateEvent("popstate"));
  });
  return link;
}

export const SETTINGS_PATH = "/admin/plugins?plugin=minishop-blacklist&tab=settings";

export function settingsLink(props: Props, t: Translate): HTMLAnchorElement {
  return adminLink(props, SETTINGS_PATH, t("open_settings"), "admin-btn");
}

export function stateMessage(text: string, role: "status" | "alert" = "status"): HTMLElement {
  const node = element("p", text, role === "alert" ? "blacklist-error" : "blacklist-muted");
  node.setAttribute("role", role);
  return node;
}

/** Host `AdminEmptyState` markup (`.admin-empty` is styled by the admin stylesheet). */
export function emptyState(
  iconName: IconName,
  title: string,
  description: string,
  actions: HTMLElement[] = [],
  role: "status" | "alert" = "status"
): HTMLElement {
  const node = element("div", undefined, "admin-empty admin-empty-card blacklist-empty");
  node.setAttribute("role", role);
  const badge = element("span", undefined, "admin-empty-icon");
  badge.append(icon(iconName, 20));
  node.append(badge, element("strong", title));
  if (description) node.append(element("p", description));
  if (actions.length) {
    const row = element("div", undefined, "admin-empty-actions");
    row.append(...actions);
    node.append(row);
  }
  return node;
}

export function errorState(t: Translate, error: unknown, retry: () => void): HTMLElement {
  return emptyState(
    "alert",
    t("request_failed_title"),
    errorText(t, error, "request_failed"),
    [withIcon(button(t("retry"), retry), "refresh")],
    "alert"
  );
}

function sourceHost(url: URL): string {
  return url.host.replace(/^www\./u, "");
}

function sourceLink(value: string, t: Translate): HTMLAnchorElement | null {
  let url: URL;
  try {
    url = new URL(value);
  } catch {
    return null;
  }
  if (!["http:", "https:"].includes(url.protocol) || url.username || url.password) return null;
  const label = t("evidence", { host: url.host });
  const link = element("a", undefined, "blacklist-source-link");
  link.append(element("span", sourceHost(url)), icon("external", 12));
  link.href = url.href;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  link.title = label;
  link.setAttribute("aria-label", label);
  return link;
}

export function reasonList(reasons: Reason[], t: Translate): HTMLUListElement {
  const node = element("ul", undefined, "blacklist-reasons");
  for (const reason of reasons) {
    const item = element("li", undefined, "blacklist-reason");
    if (reason.text) {
      const text = element("span", reason.text, "blacklist-reason-text");
      text.title = reason.text;
      item.append(text);
    }
    const links = reason.links
      .map((url) => sourceLink(url, t))
      .filter((link): link is HTMLAnchorElement => link !== null);
    if (links.length) {
      const sources = element("span", undefined, "blacklist-reason-sources");
      sources.append(...links);
      item.append(sources);
    }
    if (item.childNodes.length) node.append(item);
  }
  return node;
}

export function staleNote(t: Translate): HTMLElement {
  const node = element("p", undefined, "blacklist-stale");
  node.append(icon("alert", 14), element("span", t("stale")));
  return node;
}
