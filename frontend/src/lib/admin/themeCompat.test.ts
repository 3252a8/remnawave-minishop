import { describe, expect, it } from "vitest";
import {
  hasThemeCompatReport,
  olderClassList,
  clearThemeReportRequest,
  themeCompatItems,
  themeCompatLabel,
  themeCompatOutcome,
  themeCompatVariant,
  themeReportHref,
  themeReportRequest,
  type ThemeCompatReport,
  type ThemeCompatSummary,
} from "./themeCompat";

const at = (key: string, params: Record<string, unknown> = {}) =>
  key === "period_plural_locale" ? "ru" : `${key}${JSON.stringify(params)}`;

function summary(
  level: ThemeCompatSummary["level"],
  theme_api = 1,
  counts: Partial<NonNullable<ThemeCompatSummary["counts"]>> = {}
): ThemeCompatSummary {
  return {
    level,
    theme_api,
    warnings: 0,
    core: "0123456789abcdef",
    core_version: "dev",
    classes_version: "",
    counts: {
      contract: 0,
      protected: 0,
      unprotected: 0,
      missing: 0,
      absent: 0,
      other: 0,
      ...counts,
    },
  };
}

describe("theme compatibility", () => {
  it("labels each level with the contract and what is at stake", () => {
    expect(themeCompatLabel(at, summary("contract2"))).toBe('appearance_compat_api{"api":2}');
    expect(themeCompatLabel(at, summary("broken", 1, { missing: 6 }))).toBe(
      'appearance_compat_api{"api":1} · appearance_compat_broken_many{"count":6}'
    );
    expect(themeCompatLabel(at, summary("legacy-risk", 1, { unprotected: 2 }))).toBe(
      'appearance_compat_api{"api":1} · appearance_compat_risk_few{"count":2}'
    );
    expect(themeCompatLabel(at, summary("legacy-ok"))).toContain("appearance_compat_protected");
    expect(themeCompatVariant(summary("broken"))).toBe("danger");
    expect(themeCompatVariant(summary("contract2"))).toBe("success");
  });

  it("offers a report where there is something to show", () => {
    expect(hasThemeCompatReport(summary("broken"))).toBe(true);
    expect(hasThemeCompatReport(summary("legacy-ok"))).toBe(true);
    expect(hasThemeCompatReport(summary("contract2"))).toBe(false);
    // A theme of the second contract: its own CSS may have rules that do nothing.
    expect(hasThemeCompatReport(summary("contract2", 2, { contract: 4 }))).toBe(false);
    expect(hasThemeCompatReport(summary("broken", 2, { missing: 1 }))).toBe(true);
    expect(hasThemeCompatReport(summary("contract2", 2, { unprotected: 1 }))).toBe(true);
    expect(hasThemeCompatReport({ ...summary("contract2", 2), warnings: 1 })).toBe(true);
    expect(hasThemeCompatReport(null)).toBe(false);
  });

  it("says broken only when an update took rules from the theme", () => {
    expect(themeCompatOutcome(summary("broken", 2, { missing: 1, unprotected: 3 }))).toBe("broken");
    expect(themeCompatOutcome(summary("contract2", 2, { unprotected: 3 }))).toBe("risk");
    // Rules on what the core never had change nothing: no badge, only a line in the report.
    const never = summary("contract2", 2, { absent: 37 });
    expect(themeCompatOutcome(never)).toBe("fine");
    expect(hasThemeCompatReport(never)).toBe(true);
    expect(themeCompatOutcome(null)).toBe("fine");
  });

  it("groups items by verdict", () => {
    const report: ThemeCompatReport = {
      summary: summary("broken"),
      queries: 0,
      truncated: false,
      partial: false,
      items: [
        {
          name: ".a",
          verdict: "missing",
          rules: 1,
          selectors: [],
          reason: "",
          replacement: "",
          since: "",
        },
        {
          name: ".b",
          verdict: "protected",
          rules: 2,
          selectors: [],
          reason: "",
          replacement: "",
          since: "",
        },
      ],
    };
    expect(themeCompatItems(report, "missing").map((item) => item.name)).toEqual([".a"]);
    expect(themeCompatItems(report, "unprotected")).toEqual([]);
  });

  it("links the updater to the report in the appearance section", () => {
    expect(themeReportHref("https://shop.test/admin/stats/updater?mock=1#x", "my theme")).toBe(
      "/admin/appearance?theme_report=my+theme"
    );
    expect(themeReportHref("https://shop.test/demo/runtime/admin/stats", "ascii")).toBe(
      "/demo/runtime/admin/appearance?theme_report=ascii"
    );
  });

  it("reads the report request and clears it from the address", () => {
    const replaced: string[] = [];
    const history = {
      state: null,
      replaceState: (_state: unknown, _title: string, url: string) => replaced.push(url),
    } as unknown as History;
    const location = {
      pathname: "/admin/appearance",
      search: "?theme_report=ascii&tab=1",
      hash: "#top",
    } as Location;
    expect(themeReportRequest(location)).toBe("ascii");
    clearThemeReportRequest(location, history);
    expect(replaced).toEqual(["/admin/appearance?tab=1#top"]);
    clearThemeReportRequest({ ...location, search: "?tab=1" } as Location, history);
    expect(themeReportRequest({ ...location, search: "" } as Location)).toBe("");
    expect(replaced).toHaveLength(1);
  });
});

describe("the version of the list of the core's classes", () => {
  const summary = { level: "legacy-ok", theme_api: 1, warnings: 0, core: "" } as const;
  it("is named only when the shop runs another one", () => {
    const of = (core_version: string, classes_version: string) =>
      olderClassList({ ...summary, core_version, classes_version });
    expect(of("v3.10.0+gabc1234", "v3.10.0")).toBe("");
    expect(of("v3.10.0+gabc1234", "v3.9.0+dev")).toBe("v3.9.0+dev");
    expect(of("v3.10.1", "v3.10.0")).toBe("v3.10.0");
    expect(of("", "")).toBe("");
  });
});
