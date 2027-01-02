import { ADMIN_SECTIONS, APP_SECTION_PATHS } from "./constants";

export type WebappSection =
  | "extensions"
  | "home"
  | "invite"
  | "partner"
  | "install"
  | "trial"
  | "devices"
  | "family"
  | "support"
  | "settings"
  | "payment-history"
  | "notifications"
  | "security"
  | "surveys"
  | "status"
  | "admin";

type AdminUserRouteId = string | number | boolean | null | undefined;

export function normalizeSection(value: unknown): WebappSection {
  const section = String(value || "")
    .trim()
    .toLowerCase();
  if (
    section === "extensions" ||
    section === "invite" ||
    section === "partner" ||
    section === "install" ||
    section === "trial" ||
    section === "devices" ||
    section === "family" ||
    section === "support" ||
    section === "settings" ||
    section === "payment-history" ||
    section === "notifications" ||
    section === "security" ||
    section === "surveys" ||
    section === "status" ||
    section === "admin"
  ) {
    return section;
  }
  return "home";
}

const ADMIN_SECTION_SLUG_RE = /^[a-z0-9][a-z0-9_-]*$/;

export function normalizeAdminSection(value: unknown): string {
  const section = String(value || "")
    .trim()
    .toLowerCase();
  if (ADMIN_SECTIONS.has(section)) return section;
  // Extension sections register in the admin bundle's registry, which is not
  // loaded at boot. Keep any well-formed slug so extension deep links survive
  // until the admin panel validates them against the full section registry;
  // only malformed slugs fall back to the dashboard here.
  return ADMIN_SECTION_SLUG_RE.test(section) ? section : "stats";
}

function normalizePathname(pathname: unknown): string {
  const normalized = String(pathname || "")
    .trim()
    .replace(/\/+$/, "");
  return normalized || "/";
}

export function stripRoutePrefix(pathname: unknown, routePrefix: unknown = ""): string {
  const path = normalizePathname(pathname);
  const prefix = normalizePathname(routePrefix);
  if (prefix === "/") return path;
  if (path.toLowerCase() === prefix.toLowerCase()) return "/";
  if (path.toLowerCase().startsWith(`${prefix.toLowerCase()}/`)) {
    return path.slice(prefix.length) || "/";
  }
  return path;
}

export function withRoutePrefix(pathname: unknown, routePrefix: unknown = ""): string {
  const path = normalizePathname(pathname);
  const prefix = normalizePathname(routePrefix);
  if (prefix === "/") return path;
  if (path === "/") return prefix;
  return `${prefix}${path}`;
}

export const GIFT_CHECKOUT_PATH = "/invite/gifts/new";
const INVITE_SUBSECTIONS = ["referrals", "gifts", "codes"] as const;
const PARTNER_SUBSECTIONS = ["links", "balance", "clients", "commissions", "withdrawals"] as const;

export function inviteSubsectionFromPath(pathname: unknown, routePrefix = "") {
  const path = stripRoutePrefix(pathname, routePrefix).toLowerCase();
  if (path === GIFT_CHECKOUT_PATH) return "gifts";
  return INVITE_SUBSECTIONS.find((subsection) => path === `/invite/${subsection}`);
}

export function partnerSubsectionFromPath(pathname: unknown, routePrefix = "") {
  const path = stripRoutePrefix(pathname, routePrefix).toLowerCase();
  return PARTNER_SUBSECTIONS.find((subsection) => path === `/partner/${subsection}`);
}

export function isCustomerSectionPath(path: string): boolean {
  return (
    Object.entries(APP_SECTION_PATHS).some(
      ([section, value]) => section !== "admin" && value === path
    ) ||
    Boolean(inviteSubsectionFromPath(path)) ||
    PARTNER_SUBSECTIONS.some((subsection) => path === `/partner/${subsection}`) ||
    path === PLANS_PATH ||
    supportViewFromPath(path).name !== "home" ||
    /^\/support\/\d+$/.test(path)
  );
}

export function sectionFromPath(pathname: unknown, routePrefix: unknown = ""): WebappSection {
  const normalizedPath = String(pathname || "")
    .trim()
    .replace(/\/+$/, "");
  const routePath = stripRoutePrefix(normalizedPath, routePrefix).toLowerCase().replace(/\/+$/, "");
  if (!routePath || routePath === "/") return "home";
  if (routePath === "/extensions" || routePath.startsWith("/extensions/")) return "extensions";
  if (routePath === "/admin" || routePath.startsWith("/admin/")) return "admin";
  if (routePath === "/support" || routePath.startsWith("/support/")) return "support";
  if (inviteSubsectionFromPath(routePath)) return "invite";
  if (partnerSubsectionFromPath(routePath)) return "partner";
  if (routePath === "/home/surveys") return "surveys";
  if (routePath === "/settings/notifications") return "notifications";
  if (routePath === "/settings/payments") return "payment-history";
  if (routePath === "/settings/security") return "security";
  const section = routePath.startsWith("/") ? routePath.slice(1) : routePath;
  return normalizeSection(section);
}

/**
 * Checkout route.
 *
 * Plan selection is a modal over the home screen rather than a screen of its
 * own, so this path is not a section: it renders home and opens the modal,
 * then the URL settles back on home.
 */
export const PLANS_PATH = "/plans";
export const CHECKOUT_PATH = "/checkout";

export function publicInstallTokenFromPath(pathname: unknown): string {
  const normalized = String(pathname || "")
    .trim()
    .replace(/\/+$/, "");
  const match = normalized.match(/^\/s\/([a-f0-9]{32})$/i);
  return match ? match[1].toLowerCase() : "";
}

export function adminSectionFromPath(pathname: unknown, routePrefix: unknown = ""): string {
  const normalized = stripRoutePrefix(pathname, routePrefix).toLowerCase().replace(/\/+$/, "");
  const m = normalized.match(/^\/admin\/([a-z0-9_-]+)(?:\/.*)?$/);
  return normalizeAdminSection(m ? m[1] : "");
}

export const ADMIN_UPDATER_PATH = "/admin/stats/updater";

export function isAdminUpdaterPath(pathname: unknown, routePrefix: unknown = ""): boolean {
  return stripRoutePrefix(pathname, routePrefix).toLowerCase() === ADMIN_UPDATER_PATH;
}

function decodePathSegment(segment: string): string {
  try {
    return decodeURIComponent(segment);
  } catch {
    return segment;
  }
}

export function adminSettingsPathFromPath(pathname: unknown, routePrefix: unknown = ""): string[] {
  const normalized = stripRoutePrefix(pathname, routePrefix).replace(/\/+$/, "");
  const m = normalized.match(/^\/admin\/settings(?:\/(.*))?$/i);
  if (!m?.[1]) return [];
  return m[1]
    .split("/")
    .map((segment) => decodePathSegment(segment).trim())
    .filter(Boolean)
    .slice(0, 3);
}

export function adminPartnersDeepLinkFromPath(
  pathname: unknown,
  routePrefix: unknown = ""
): string {
  const normalized = stripRoutePrefix(pathname, routePrefix).replace(/\/+$/, "");
  const match = normalized.match(
    /^\/admin\/partners\/(?:partners|applications|withdrawals|(?:partner|applications|withdrawals)\/[a-z0-9][a-z0-9_-]*)$/i
  );
  return match ? match[0] : "";
}

export function adminUserIdFromPath(
  pathname: unknown,
  routePrefix: unknown = ""
): number | string | null {
  const normalized = stripRoutePrefix(pathname, routePrefix).toLowerCase().replace(/\/+$/, "");
  const m = normalized.match(/^\/admin\/users\/(-?\d+|ms_[a-f0-9]{32})$/);
  return m ? (m[1].startsWith("ms_") ? m[1] : Number(m[1])) : null;
}

export function adminPaymentIdFromPath(
  pathname: unknown,
  routePrefix: unknown = ""
): number | null {
  const normalized = stripRoutePrefix(pathname, routePrefix).toLowerCase().replace(/\/+$/, "");
  const m = normalized.match(/^\/admin\/payments\/(\d+)$/);
  return m ? Number(m[1]) : null;
}

export function adminPaymentsUserIdFromPath(
  pathname: unknown,
  routePrefix: unknown = ""
): number | string | null {
  const normalized = stripRoutePrefix(pathname, routePrefix).toLowerCase().replace(/\/+$/, "");
  const m = normalized.match(/^\/admin\/payments\/users\/(-?\d+|ms_[a-f0-9]{32})$/);
  return m ? (m[1].startsWith("ms_") ? m[1] : Number(m[1])) : null;
}

/** What the support section shows apart from an opened ticket. */
export type SupportView =
  | { name: "home" }
  | { name: "new" }
  | { name: "topic"; id: string }
  | { name: "article"; slug: string };

const SUPPORT_TOPIC_RE = /^\/support\/topics\/([a-z0-9][a-z0-9-]{0,47})$/;
const SUPPORT_ARTICLE_RE =
  /^\/support\/help\/([a-z0-9][a-z0-9-]{0,63}(?:\/[a-z0-9][a-z0-9-]{0,63})*)$/;

export function supportViewFromPath(pathname: unknown, routePrefix: unknown = ""): SupportView {
  const path = stripRoutePrefix(pathname, routePrefix).toLowerCase();
  if (isSupportCreatePath(path)) return { name: "new" };
  const topic = path.match(SUPPORT_TOPIC_RE);
  if (topic) return { name: "topic", id: topic[1] };
  const article = path.match(SUPPORT_ARTICLE_RE);
  return article && article[1].length <= 256
    ? { name: "article", slug: article[1] }
    : { name: "home" };
}

export function supportViewPath(view: SupportView, routePrefix: unknown = ""): string {
  const path =
    view.name === "new"
      ? "/support/new"
      : view.name === "topic"
        ? `/support/topics/${view.id}`
        : view.name === "article"
          ? `/support/help/${view.slug}`
          : "/support";
  return withRoutePrefix(path, routePrefix);
}

export function isSupportCreatePath(pathname: unknown, routePrefix: unknown = ""): boolean {
  const normalized = stripRoutePrefix(pathname, routePrefix).toLowerCase().replace(/\/+$/, "");
  return normalized === "/support/new";
}

export function supportTicketIdFromPath(
  pathname: unknown,
  routePrefix: unknown = ""
): number | null {
  const normalized = stripRoutePrefix(pathname, routePrefix).toLowerCase().replace(/\/+$/, "");
  const m = normalized.match(/^\/support\/(\d+)$/);
  return m ? Number(m[1]) : null;
}

export function adminSupportTicketIdFromPath(
  pathname: unknown,
  routePrefix: unknown = ""
): number | null {
  const normalized = stripRoutePrefix(pathname, routePrefix).toLowerCase().replace(/\/+$/, "");
  const m = normalized.match(/^\/admin\/support\/(\d+)$/);
  return m ? Number(m[1]) : null;
}

export function syncSectionPath(
  section: unknown,
  replace = false,
  adminSection: string | null = null,
  adminUserId: AdminUserRouteId = null,
  routePrefix = ""
): void {
  if (window.location.protocol === "file:") return;
  const normalized = normalizeSection(section);
  let targetPath = APP_SECTION_PATHS[normalized] || APP_SECTION_PATHS.home;
  if (replace && normalized === "invite") {
    // The invite screen consumes the checkout intent once it is mounted after sign-in.
    if (stripRoutePrefix(window.location.pathname, routePrefix) === GIFT_CHECKOUT_PATH) return;
    const subsection = inviteSubsectionFromPath(window.location.pathname, routePrefix);
    if (subsection) targetPath = `/invite/${subsection}`;
  }
  if (replace && normalized === "partner") {
    const subsection = partnerSubsectionFromPath(window.location.pathname, routePrefix);
    if (subsection) targetPath = `/partner/${subsection}`;
  }
  if (normalized === "admin") {
    const adm =
      adminSection || adminSectionFromPath(window.location.pathname, routePrefix) || "stats";
    const clearAdminUser = adminUserId === 0 || adminUserId === false;
    const uid: string | number | null =
      clearAdminUser || adminUserId === true
        ? null
        : (adminUserId ??
          (adm === "users" ? adminUserIdFromPath(window.location.pathname, routePrefix) : null));
    const supportTicketId =
      adm === "support"
        ? adminSupportTicketIdFromPath(window.location.pathname, routePrefix)
        : null;
    const paymentId =
      adm === "payments" ? adminPaymentIdFromPath(window.location.pathname, routePrefix) : null;
    const paymentUserId =
      adm === "payments" && !clearAdminUser
        ? adminPaymentsUserIdFromPath(window.location.pathname, routePrefix)
        : null;
    const settingsPath =
      adm === "settings" ? adminSettingsPathFromPath(window.location.pathname, routePrefix) : [];
    const partnersDeepLink =
      adm === "partners"
        ? adminPartnersDeepLinkFromPath(window.location.pathname, routePrefix)
        : "";
    if (adm === "users" && uid) targetPath = `/admin/users/${uid}`;
    else if (adm === "support" && supportTicketId) targetPath = `/admin/support/${supportTicketId}`;
    else if (adm === "payments" && paymentUserId)
      targetPath = `/admin/payments/users/${paymentUserId}`;
    else if (adm === "payments" && paymentId) targetPath = `/admin/payments/${paymentId}`;
    else if (adm === "settings" && settingsPath.length)
      targetPath = `/admin/settings/${settingsPath.map(encodeURIComponent).join("/")}`;
    else if (partnersDeepLink) targetPath = partnersDeepLink;
    else if (adm === "stats" && isAdminUpdaterPath(window.location.pathname, routePrefix))
      targetPath = ADMIN_UPDATER_PATH;
    else targetPath = `/admin/${adm}`;
  }
  if (normalized === "extensions") {
    const current = stripRoutePrefix(window.location.pathname, routePrefix);
    if (/^\/extensions\/[a-z][a-z0-9_-]{0,63}\/[a-z][a-z0-9-]{1,63}$/.test(current))
      targetPath = current;
  }
  targetPath = withRoutePrefix(targetPath, routePrefix);
  if (window.location.pathname === targetPath) return;
  const nextUrl = `${targetPath}${window.location.search}${window.location.hash}`;
  window.history[replace ? "replaceState" : "pushState"](null, "", nextUrl);
}
