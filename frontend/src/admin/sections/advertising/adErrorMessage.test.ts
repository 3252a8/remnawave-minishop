import { describe, expect, it } from "vitest";
import ru from "../../../../../locales/ru.json";
import en from "../../../../../locales/en.json";

import { adErrorMessage } from "./types";

function translator(bundle: Record<string, string>) {
  return (key: string, params: Record<string, unknown> = {}) =>
    (bundle[`admin_${key}`] || "").replace(/\{(\w+)\}/g, (_match, name: string) =>
      String(params[name] ?? "")
    );
}

const at = translator(en as Record<string, string>);

describe("advertising error messages", () => {
  it("explains an import problem instead of showing the server code", () => {
    expect(adErrorMessage({ ok: false, error: "invalid_import_timezone" }, at)).toBe(
      "Action failed: Choose a valid file timezone."
    );
  });

  it("uses the shared admin translation for common codes", () => {
    expect(adErrorMessage({ ok: false, error: "not_found", message: "not_found" }, at)).toBe(
      `Action failed: ${en.admin_error_not_found}`
    );
  });

  it("never shows an unknown code", () => {
    expect(adErrorMessage({ ok: false, error: "advertising_namespace_invalid" }, at)).toBe(
      en.admin_ads_action_failed_generic
    );
    expect(adErrorMessage({}, at)).toBe(en.admin_ads_action_failed_generic);
  });

  it("has both base translations for every advertising code", () => {
    const codes = [
      "aggregate_import_cannot_identify_users",
      "ambiguous_import_match",
      "ambiguous_import_timestamp",
      "duplicate_ad_utm_rule",
      "duplicate_import",
      "duplicate_import_interval",
      "empty_import",
      "import_revision_requires_confirmation",
      "import_row_limit",
      "import_size_or_delimiter",
      "incompatible_import_overlap",
      "invalid_ad_amount",
      "invalid_ad_amount_precision",
      "invalid_ad_landing_path",
      "invalid_ad_period",
      "invalid_ad_start_param",
      "invalid_ad_utm",
      "invalid_import_columns",
      "invalid_import_currency",
      "invalid_import_row",
      "invalid_import_state",
      "invalid_import_timestamp",
      "invalid_import_timezone",
      "missing_import_interval_end",
      "personal_activation_code_not_allowed",
    ];
    for (const [locale, bundle] of Object.entries({ ru, en }) as [
      string,
      Record<string, string>,
    ][]) {
      const translate = translator(bundle);
      const generic = bundle.admin_ads_action_failed_generic;
      expect(generic, locale).toBeTruthy();
      for (const code of codes) {
        const message = adErrorMessage({ ok: false, error: code }, translate);
        expect(message, `${locale}:${code}`).not.toBe(generic);
        expect(message, `${locale}:${code}`).not.toContain(code);
      }
    }
  });
});
