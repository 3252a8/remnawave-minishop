/**
 * The compatibility of a theme with the theme contract, as the library shows
 * it: the level badge, whether the theme has a report, the report link that
 * the updater gives, and the order of the report sections.
 * The server computes it (`config/theme_packages/compat.py`).
 */
import type { components } from "../api/openapi.generated";
import type { AdminBadgeVariant } from "$components/patterns/admin/types";
import { atPlural } from "./plural";

export type ThemeCompatSummary = components["schemas"]["CompatSummary"];
export type ThemeCompatReport = components["schemas"]["CompatReport"];
export type ThemeCompatItem = components["schemas"]["CompatItem"];
export type ThemeCompatLevel = ThemeCompatSummary["level"];
export type ThemeCompatVerdict = ThemeCompatItem["verdict"];
type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;

/** The query parameter of the appearance section that opens a report. */
export const THEME_REPORT_PARAM = "theme_report";

export const THEME_COMPAT_VERDICTS: readonly ThemeCompatVerdict[] = [
  "missing",
  "unprotected",
  "protected",
  "contract",
  "absent",
];

const VARIANTS: Record<ThemeCompatLevel, AdminBadgeVariant> = {
  contract2: "success",
  "legacy-ok": "info",
  "legacy-risk": "warning",
  broken: "danger",
};

/**
 * What an update did to a theme, one answer for its card and for the editor's section: it
 * took rules away, it may take some, or nothing is at stake.
 */
export function themeCompatOutcome(
  summary: ThemeCompatSummary | null | undefined
): "broken" | "risk" | "fine" {
  if (summary?.level === "broken") return "broken";
  return summary?.counts?.unprotected ? "risk" : "fine";
}

export function themeCompatVariant(summary: ThemeCompatSummary): AdminBadgeVariant {
  return VARIANTS[summary.level];
}

export function themeCompatLabel(at: Translate, summary: ThemeCompatSummary): string {
  if (summary.level === "contract2") return at("appearance_compat_api", { api: 2 }, "Contract 2");
  const contract = at(
    "appearance_compat_api",
    { api: summary.theme_api },
    `Contract ${summary.theme_api}`
  );
  const detail =
    summary.level === "broken"
      ? atPlural(at, "appearance_compat_broken", summary.counts?.missing ?? 0)
      : summary.level === "legacy-risk"
        ? atPlural(at, "appearance_compat_risk", summary.counts?.unprotected ?? 0)
        : at("appearance_compat_protected_short", {}, "protected");
  return `${contract} · ${detail}`;
}

/**
 * The version the list of the core's classes was made for, when the shop runs another one:
 * the list is written for a release, so between releases a verdict on a class may be late.
 */
export function olderClassList(summary: ThemeCompatSummary): string {
  const list = summary.classes_version || "";
  return list === (summary.core_version || "").split("+")[0] ? "" : list;
}

/**
 * Themes of the first contract have a report: what to replace before it breaks. One of
 * the second has it when there is something to show: rules that do nothing or lean on
 * the core's inner classes, and warnings.
 */
export function hasThemeCompatReport(summary: ThemeCompatSummary | null | undefined): boolean {
  if (!summary) return false;
  if (summary.theme_api < 2) return summary.level !== "contract2";
  const { missing = 0, unprotected = 0, absent = 0 } = summary.counts || {};
  return Boolean(missing || unprotected || absent || summary.warnings);
}

export function themeCompatItems(
  report: ThemeCompatReport,
  verdict: ThemeCompatVerdict
): ThemeCompatItem[] {
  return (report.items ?? []).filter((item) => item.verdict === verdict);
}

/** The address of the report of `key` in the appearance section of this admin. */
export function themeReportHref(currentUrl: string, key: string): string {
  const url = new URL(currentUrl);
  const admin = url.pathname.match(/^(.*?\/admin)(?:\/|$)/);
  url.pathname = (admin ? admin[1] : "/admin") + "/appearance";
  url.search = new URLSearchParams({ [THEME_REPORT_PARAM]: key }).toString();
  url.hash = "";
  return url.pathname + url.search;
}

/** The theme whose report the address of the section asks for. */
export function themeReportRequest(location: Location): string {
  return new URLSearchParams(location.search).get(THEME_REPORT_PARAM) || "";
}

/** Removes the report request once the report is open, so a reload does not reopen it. */
export function clearThemeReportRequest(location: Location, history: History): void {
  const params = new URLSearchParams(location.search);
  if (!params.has(THEME_REPORT_PARAM)) return;
  params.delete(THEME_REPORT_PARAM);
  const search = params.toString();
  history.replaceState(
    history.state,
    "",
    `${location.pathname}${search ? `?${search}` : ""}${location.hash}`
  );
}
