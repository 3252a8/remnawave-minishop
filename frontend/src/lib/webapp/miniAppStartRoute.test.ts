import { describe, expect, it } from "vitest";

import {
  miniAppLaunchPath,
  miniAppPathFromSearch,
  miniAppPathFromStartParam,
} from "./miniAppStartRoute.js";
import { sectionFromPath } from "./routes.js";

describe("Mini App start routes", () => {
  it.each([
    ["admin_ticket_42", "/admin/support/42"],
    ["admin_user_100200300", "/admin/users/100200300"],
    ["admin_user_-42", "/admin/users/-42"],
    [
      "admin_user_ms_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      "/admin/users/ms_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    ],
    ["ticket_7", "/support/7"],
    ["plan_standard__months_3__traffic_200", "/checkout"],
    [`checkout_${"ab".repeat(16)}`, "/checkout"],
    ["plans", "/plans"],
    ["invite", "/invite"],
    ["page_ref", "/invite/referrals"],
    ["page_gifts", "/invite/gifts"],
    ["page_gift-new", "/invite/gifts/new"],
    ["page_codes", "/invite/codes"],
    ["page_support-new", "/support/new"],
    ["page_security", "/settings/security"],
    ["page_family", "/family"],
    ["page_Family", "/family"],
    ["page_status", "/status"],
    ["page_partner-commissions", "/partner/commissions"],
    ["ext_sample__tools__services", "/extensions/sample__tools/services"],
    ["partner", "/partner"],
    ["Support", "/support"],
    ["devices", "/devices"],
    ["notifications", "/settings/notifications"],
    ["payment-history", "/settings/payments"],
    ["home", "/home"],
  ])("maps %s to %s", (startParam, expected) => {
    expect(miniAppPathFromStartParam(startParam)).toBe(expected);
  });

  it("ignores unrelated and malformed start parameters", () => {
    expect(miniAppPathFromStartParam("promo_SAVE20")).toBeNull();
    expect(miniAppPathFromStartParam("admin_ticket_bad")).toBeNull();
    expect(miniAppPathFromStartParam("admin_user_ms_bad")).toBeNull();
  });

  it("never routes a bare section into the admin panel", () => {
    // Section payloads travel in links authored for customers; admin deep
    // links keep their own admin_* prefixes.
    expect(miniAppPathFromStartParam("admin")).toBeNull();
    expect(miniAppPathFromStartParam("page_admin")).toBeNull();
    expect(miniAppPathFromStartParam("page_toString")).toBeNull();
  });

  it("leaves the word family to the shop's own links", () => {
    // It may already be an invitation or advertising code, and the longer one is a secret.
    for (const code of ["family", "Family", "family_sale", `family_${"F".repeat(43)}`]) {
      expect(miniAppPathFromStartParam(code)).toBeNull();
      expect(miniAppPathFromSearch(`?startapp=${code}`)).toBeNull();
    }
  });

  it("reads the Telegram launch data without losing the nested section", () => {
    expect(miniAppLaunchPath("?startapp=home", "#tgWebAppStartParam=page_ref", "")).toBe(
      "/invite/referrals"
    );
    expect(miniAppLaunchPath("", "", "start_param=page_ref")).toBe("/invite/referrals");
    expect(miniAppLaunchPath("", "", "", "page_ref")).toBe("/invite/referrals");
    expect(sectionFromPath("/demo/runtime/invite/referrals", "/demo/runtime")).toBe("invite");
  });

  it("prefers the Telegram launch parameter", () => {
    expect(miniAppPathFromSearch("?startapp=ticket_1&tgWebAppStartParam=admin_ticket_42")).toBe(
      "/admin/support/42"
    );
  });

  it.each(["tgWebAppStartParam", "startapp", "start_param"])(
    "opens payment history from %s",
    (key) => {
      expect(miniAppPathFromSearch(`?${key}=payment-history`)).toBe("/settings/payments");
    }
  );
});
