import { describe, expect, it } from "vitest";

import {
  adminPaymentsUserIdFromPath,
  adminPartnersDeepLinkFromPath,
  adminSectionFromPath,
  adminUserIdFromPath,
  isCustomerSectionPath,
  isSupportCreatePath,
  normalizeAdminSection,
  sectionFromPath,
  supportTicketIdFromPath,
  supportViewFromPath,
  supportViewPath,
} from "./routes";

describe("admin user links", () => {
  const minishopId = `ms_${"a".repeat(32)}`;

  it("opens stable Minishop IDs in user and payment contexts", () => {
    expect(adminUserIdFromPath(`/admin/users/${minishopId}`)).toBe(minishopId);
    expect(adminPaymentsUserIdFromPath(`/admin/payments/users/${minishopId}`)).toBe(minishopId);
    expect(adminUserIdFromPath(`/demo/admin/users/${minishopId}`, "/demo")).toBe(minishopId);
  });

  it("keeps old numeric links and rejects malformed IDs", () => {
    expect(adminUserIdFromPath("/admin/users/-42")).toBe(-42);
    expect(adminPaymentsUserIdFromPath("/admin/payments/users/42")).toBe(42);
    expect(adminUserIdFromPath("/admin/users/ms_bad")).toBeNull();
  });
});

describe("sectionFromPath", () => {
  it("recognizes payment history as a Settings subsection", () => {
    expect(sectionFromPath("/settings/payments")).toBe("payment-history");
    expect(sectionFromPath("/demo/runtime/settings/payments", "/demo/runtime")).toBe(
      "payment-history"
    );
  });
  it("recognizes notification preferences as a Settings subsection", () => {
    expect(sectionFromPath("/settings/notifications")).toBe("notifications");
    expect(sectionFromPath("/demo/runtime/settings/notifications", "/demo/runtime")).toBe(
      "notifications"
    );
  });
});

describe("shared access route", () => {
  it("opens its own section and nothing below it", () => {
    expect(sectionFromPath("/family")).toBe("family");
    expect(sectionFromPath("/demo/runtime/Family/", "/demo/runtime")).toBe("family");
    expect(sectionFromPath("/family/members")).toBe("home");
    expect(isCustomerSectionPath("/family")).toBe(true);
  });
  it("keeps the admin list apart", () => {
    expect(sectionFromPath("/admin/family")).toBe("admin");
    expect(adminSectionFromPath("/admin/family")).toBe("family");
  });
});

describe("support create routes", () => {
  it("recognizes the dedicated create path with normalized prefixes and trailing slashes", () => {
    expect(isSupportCreatePath("/support/new")).toBe(true);
    expect(isSupportCreatePath("/demo/runtime/SUPPORT/NEW/", "/demo/runtime")).toBe(true);
    expect(sectionFromPath("/demo/runtime/support/new", "/demo/runtime")).toBe("support");
  });

  it("keeps creation separate from ticket IDs and rejects nested or similar paths", () => {
    expect(supportTicketIdFromPath("/support/new")).toBeNull();
    for (const path of ["/support", "/support/42", "/support/news", "/support/new/more"]) {
      expect(isSupportCreatePath(path)).toBe(false);
    }
  });
});

describe("normalizeAdminSection", () => {
  it("keeps known core sections", () => {
    expect(normalizeAdminSection("users")).toBe("users");
    expect(normalizeAdminSection(" Stats ")).toBe("stats");
  });

  it("preserves well-formed extension slugs until the registry can validate them", () => {
    expect(normalizeAdminSection("pro-analytics")).toBe("pro-analytics");
    expect(normalizeAdminSection("ext_section2")).toBe("ext_section2");
  });

  it("falls back to the dashboard for malformed slugs", () => {
    expect(normalizeAdminSection("")).toBe("stats");
    expect(normalizeAdminSection(null)).toBe("stats");
    expect(normalizeAdminSection("-leading-dash")).toBe("stats");
    expect(normalizeAdminSection("with space")).toBe("stats");
    expect(normalizeAdminSection("path/../traversal")).toBe("stats");
  });
});

describe("adminSectionFromPath", () => {
  it("keeps extension deep links intact", () => {
    expect(adminSectionFromPath("/admin/pro-analytics")).toBe("pro-analytics");
    expect(adminSectionFromPath("/prefix/admin/pro-leads", "/prefix")).toBe("pro-leads");
  });

  it("normalizes unknown malformed segments and the bare admin path", () => {
    expect(adminSectionFromPath("/admin")).toBe("stats");
    expect(adminSectionFromPath("/admin/")).toBe("stats");
  });
});

describe("adminPartnersDeepLinkFromPath", () => {
  it("preserves partner-program list routes", () => {
    expect(adminPartnersDeepLinkFromPath("/admin/partners/partners")).toBe(
      "/admin/partners/partners"
    );
    expect(
      adminPartnersDeepLinkFromPath("/demo/runtime/admin/partners/applications/", "/demo/runtime")
    ).toBe("/admin/partners/applications");
    expect(adminPartnersDeepLinkFromPath("/admin/partners/withdrawals")).toBe(
      "/admin/partners/withdrawals"
    );
  });

  it("preserves supported partner-program detail routes", () => {
    expect(adminPartnersDeepLinkFromPath("/admin/partners/partner/PT-104")).toBe(
      "/admin/partners/partner/PT-104"
    );
    expect(
      adminPartnersDeepLinkFromPath(
        "/demo/runtime/admin/partners/applications/APP-1042",
        "/demo/runtime"
      )
    ).toBe("/admin/partners/applications/APP-1042");
    expect(adminPartnersDeepLinkFromPath("/admin/partners/withdrawals/WD-502/")).toBe(
      "/admin/partners/withdrawals/WD-502"
    );
  });

  it("rejects the base route, unknown detail kinds and nested identifiers", () => {
    expect(adminPartnersDeepLinkFromPath("/admin/partners")).toBe("");
    expect(adminPartnersDeepLinkFromPath("/admin/partners/unknown/PT-104")).toBe("");
    expect(adminPartnersDeepLinkFromPath("/admin/partners/partner/PT-104/more")).toBe("");
  });

  it("reads and writes the addresses inside support", () => {
    for (const [path, view] of [
      ["/support", { name: "home" }],
      ["/support/new", { name: "new" }],
      ["/support/topics/connect", { name: "topic", id: "connect" }],
      ["/support/help/guides/install", { name: "article", slug: "guides/install" }],
    ] as const) {
      expect(supportViewFromPath(`/shop${path}/`, "/shop")).toEqual(view);
      expect(supportViewPath(view, "/shop")).toBe(`/shop${path}`);
    }
    for (const path of [
      "/support/42",
      "/support/help",
      "/support/help/a//b",
      "/support/topics/A b",
    ])
      expect(supportViewFromPath(path)).toEqual({ name: "home" });
  });
});
