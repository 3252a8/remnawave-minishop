import { describe, expect, it } from "vitest";

import {
  normalizeThemeImportFailure,
  refusedThemeFiles,
  themeImportRecommendations,
  themeImportWarning,
} from "./themeImportReport.js";

const at = (_key: string, _params?: Record<string, unknown>, fallback = "") => fallback;

describe("theme import failure reports", () => {
  it("keeps the operation code and actionable detail", () => {
    expect(
      normalizeThemeImportFailure({ error: "missing_css_file", detail: "ocean/style.css" })
    ).toEqual({ code: "missing_css_file", detail: "ocean/style.css" });
  });

  it("reads nested API errors", () => {
    expect(
      normalizeThemeImportFailure({ error: { code: "repository_ref_not_found", detail: "v2" } })
    ).toEqual({ code: "repository_ref_not_found", detail: "v2" });
  });

  it("says that a theme of the editor leaves it", () => {
    expect(themeImportWarning("editor_theme_replaced", "", at)).toContain("no builder.json");
    expect(themeImportWarning("editor_theme_repository", "", at)).toContain("repository");
    expect(themeImportWarning("legacy_package", "", at)).toContain("metadata");
  });

  it("names the purchase templates the shop did not take", () => {
    const pictures = { key: "a", file: "media/1.png", reason: "checkout_asset_too_large" };
    const template = { key: "a", file: "checkout/sale.json", reason: "based_on: no such base" };
    expect(refusedThemeFiles({ refused_files: [pictures] })).toEqual({ count: 1, templates: "" });
    expect(refusedThemeFiles({ refused_files: [pictures, template] })).toEqual({
      count: 2,
      templates: "checkout/sale.json: based_on: no such base",
    });
    expect(refusedThemeFiles({ ok: true }).count).toBe(0);
  });

  it("returns source-specific repair guidance and a clean retry step", () => {
    const recommendations = themeImportRecommendations("repository_ref_not_found", at);

    expect(recommendations[0]).toContain("public HTTPS GitHub or GitLab repository");
    expect(recommendations[0]).toContain("branch, tag, commit");
    expect(recommendations[1]).toContain("start a new import");
  });
});
