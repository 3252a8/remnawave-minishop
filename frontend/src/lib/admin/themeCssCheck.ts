/**
 * «Check» of the theme's own CSS in the editor: the server reads the text as it is
 * (`config/theme_packages/css_check.py`), here its messages get their words.
 */
import type { components } from "$lib/api/openapi.generated";
import { builtApiPath, unwrap } from "$lib/webapp/publicApi";
import type { Translate } from "$lib/webapp/types";
import type { AdminApi } from "./checkoutLayoutsApi";

export type ThemeCssCheck = components["schemas"]["CssCheckOut"];
export type ThemeCssIssue = components["schemas"]["CssIssue"];

/** What saving refuses in a sheet and has words of its own; the rest are told by the code. */
export const CSS_REFUSALS = [
  "external_css_url",
  "missing_css_asset",
  "css_import_not_allowed",
  "invalid_css",
  "invalid_css_url",
  "unsafe_css_property",
  "unsafe_css_function",
  "css_too_large",
  "css_too_deep",
] as const;

export function isCssRefusal(code: string): boolean {
  return (CSS_REFUSALS as readonly string[]).includes(code);
}

export type ThemeCssIssueGroup = {
  text: string;
  kind: ThemeCssIssue["kind"];
  error: boolean;
  lines: number[];
};

/** The issues by what they say, each with the lines it is about, in the order of the check. */
export function cssIssueGroups(
  at: Translate,
  issues: readonly ThemeCssIssue[],
  moved = false
): ThemeCssIssueGroup[] {
  const groups = new Map<string, ThemeCssIssueGroup>();
  for (const issue of issues) {
    const text = cssIssueText(at, issue, moved);
    const group = groups.get(text) ?? {
      text,
      kind: issue.kind,
      error: Boolean(issue.error),
      lines: [],
    };
    if (!group.lines.includes(issue.line)) group.lines.push(issue.line);
    groups.set(text, group);
  }
  return [...groups.values()];
}

/** `moved`: a sheet under the settings (core.base), where `!important` works otherwise. */
export function cssIssueText(at: Translate, issue: ThemeCssIssue, moved = false): string {
  const { kind, name = "", replacement = "", reason = "" } = issue;
  if (kind === "refused")
    return isCssRefusal(name)
      ? at(`theme_css_refused_${name}`, { value: reason })
      : at("theme_css_refused_other", { value: name });
  if (kind === "important")
    return at(
      moved ? "appearance_compat_warning_important" : "appearance_compat_warning_important_layer"
    );
  const text = at(`theme_css_issue_${kind}`, { name, replacement });
  if (kind !== "missing" && kind !== "absent") return text;
  const advice = replacement
    ? at("theme_css_instead", { name: replacement })
    : kind === "absent" && reason
      ? at("theme_css_values", { values: reason })
      : "";
  return advice ? `${text} ${advice}` : text;
}

/** Where a line of the text begins and ends. */
export function lineRange(text: string, line: number): [number, number] {
  let start = 0;
  for (let count = 1; count < line; count++) {
    const next = text.indexOf("\n", start);
    if (next < 0) break;
    start = next + 1;
  }
  const end = text.indexOf("\n", start);
  return [start, end < 0 ? text.length : end];
}

export async function checkThemeCss(
  api: AdminApi,
  key: string,
  css: string
): Promise<ThemeCssCheck> {
  const path = builtApiPath<"/api/admin/themes/builder/{key}/css-check">(
    `/admin/themes/builder/${encodeURIComponent(key)}/css-check`
  );
  return unwrap(await api(path, { method: "POST" as const, body: JSON.stringify({ css }) }));
}
