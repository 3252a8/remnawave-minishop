import { describe, expect, it } from "vitest";

import {
  ADMIN_SECTION_GROUPS,
  ADMIN_SECTIONS,
  adminSectionTabsFor,
  buildAdminSectionRouteAliases,
  defaultQueryForAdminSection,
  isAdminSectionVisible,
  mergeAdminSectionGroups,
  requiredFeatureForAdminSection,
  resolveAdminSectionId,
  sectionHeadings,
  siblingSectionsFor,
  type AdminSectionDescriptor,
} from "./registry";
import { ADMIN_SECTION_EXTENSIONS } from "./extensionRegistry";
import { createAdminSectionComponentLoader } from "../adminLazyComponents";

function section(overrides: Partial<AdminSectionDescriptor>): AdminSectionDescriptor {
  return {
    id: "extension",
    group: "operations",
    order: 1,
    i18nKey: "extension",
    fallbackLabel: "Extension",
    titleI18nKey: "extension_title",
    fallbackTitle: "Extension",
    subtitleI18nKey: "extension_subtitle",
    fallbackSubtitle: "Extension section",
    icon: null,
    component: null,
    ...overrides,
  };
}

describe("admin extension feature metadata", () => {
  it("loads both direct components and default exports without caching malformed modules", async () => {
    const loader = createAdminSectionComponentLoader();
    const component = () => ({});
    await expect(loader.load(section({ component }))).resolves.toBe(component);
    await expect(
      loader.load(section({ id: "lazy", loadComponent: async () => ({ default: {} }) }))
    ).rejects.toThrow("admin_section_component_missing:lazy");
    await expect(
      loader.load(section({ id: "lazy", loadComponent: async () => ({ default: component }) }))
    ).resolves.toBe(component);
  });

  it("keeps legacy feature descriptors hidden when unavailable", () => {
    expect(isAdminSectionVisible(section({ feature: "reports" }), new Set())).toBe(false);
  });

  it("keeps a locked extension discoverable only when opted in", () => {
    const locked = section({ requiredFeature: "reports", visibleWhenLocked: true });

    expect(requiredFeatureForAdminSection(locked)).toBe("reports");
    expect(isAdminSectionVisible(locked, new Set())).toBe(true);
    expect(isAdminSectionVisible(section({ requiredFeature: "reports" }), new Set())).toBe(false);
  });

  it("shows required features after the entitlement becomes available", () => {
    expect(
      isAdminSectionVisible(section({ requiredFeature: "reports" }), new Set(["reports"]))
    ).toBe(true);
  });
});

describe("admin navigation groups", () => {
  it("orders neutral groups overview, operations, marketing, support, system", () => {
    const coreGroupIds = ADMIN_SECTION_GROUPS.map((group) => group.id);
    expect(coreGroupIds.slice(0, 5)).toEqual([
      "overview",
      "operations",
      "marketing",
      "support",
      "system",
    ]);
    // The legacy group id stays accepted for external extensions; it renders
    // only when an extension registers a section into it.
    expect(coreGroupIds).toContain("communication");
  });

  it("keeps the core marketing and support sections in their navigation groups", () => {
    const byGroup = (groupId: string) =>
      ADMIN_SECTIONS.filter(
        (section) => section.group === groupId && !ADMIN_SECTION_EXTENSIONS.includes(section)
      )
        .sort((a, b) => a.order - b.order)
        .map((section) => section.id);
    expect(byGroup("marketing")).toEqual([
      "broadcast",
      "audiences",
      "surveys",
      "partners",
      "promos",
      "ads",
    ]);
    expect(byGroup("support")).toEqual(["support", "logs"]);
    // Core itself no longer populates the legacy group.
    expect(byGroup("communication")).toEqual([]);
  });
});

describe("admin section route resolution", () => {
  it("resolves registered core section ids case-insensitively", () => {
    expect(resolveAdminSectionId("stats")).toBe("stats");
    expect(resolveAdminSectionId(" Users ")).toBe("users");
  });

  it("returns an empty id for slugs unknown to the registry", () => {
    expect(resolveAdminSectionId("definitely-unknown")).toBe("");
    expect(resolveAdminSectionId("")).toBe("");
    expect(resolveAdminSectionId(null)).toBe("");
  });

  it("canonicalizes registered route aliases without shadowing section ids", () => {
    const aliases = buildAdminSectionRouteAliases([
      section({ id: "combined", routeAliases: ["legacy-a", "Combined", "stats"] }),
      section({ id: "stats" }),
      section({ id: "other", routeAliases: ["legacy-a", "legacy-b"] }),
    ]);

    expect(aliases.get("legacy-a")).toBe("combined");
    expect(aliases.get("legacy-b")).toBe("other");
    // A registered section id can never be redirected elsewhere.
    expect(aliases.has("stats")).toBe(false);
    expect(aliases.has("combined")).toBe(false);
  });

  it("selects the first route default whose neutral feature requirement is met", () => {
    const descriptor = section({
      routeDefaults: [
        { requiredFeature: "extension.leads", query: { tab: "leads" } },
        { query: { tab: "business" } },
      ],
    });

    expect(defaultQueryForAdminSection(descriptor, new Set(["extension.leads"]))).toEqual({
      tab: "leads",
    });
    expect(defaultQueryForAdminSection(descriptor, new Set())).toEqual({ tab: "business" });
  });
});

describe("admin extension section groups", () => {
  it("adds and deterministically orders extension groups", () => {
    expect(
      mergeAdminSectionGroups(
        [{ id: "core", order: 20, i18nKey: "core", fallbackLabel: "Core" }],
        [{ id: "reports", order: 10, i18nKey: "reports", fallbackLabel: "Reports" }]
      ).map((group) => group.id)
    ).toEqual(["reports", "core"]);
  });

  it("keeps the core descriptor when an extension reuses its id", () => {
    expect(
      mergeAdminSectionGroups(
        [{ id: "system", order: 40, i18nKey: "core_system", fallbackLabel: "System" }],
        [{ id: "system", order: 1, i18nKey: "extension_system", fallbackLabel: "Override" }]
      )
    ).toEqual([{ id: "system", order: 40, i18nKey: "core_system", fallbackLabel: "System" }]);
  });
});

describe("admin section tabs", () => {
  it("ships none from core, so every section renders exactly as before", () => {
    for (const item of ADMIN_SECTIONS) {
      expect(adminSectionTabsFor(item.id, new Set(["reports"]))).toEqual([]);
    }
  });

  it("shows a core section as a tab while the shop uses it or it is open", () => {
    const ids = (active: string, features: string[]) =>
      siblingSectionsFor("users", active, new Set(features)).map((item) => item.id);
    expect(ids("users", [])).toEqual([]);
    expect(ids("users", ["shared_access"])).toEqual(["family"]);
    expect(ids("family", [])).toEqual(["family"]);
    expect(siblingSectionsFor("payments", "payments", new Set(["shared_access"]))).toEqual([]);
  });

  it("keeps the title of the host over its tab", () => {
    const headings = sectionHeadings(
      (key) => key,
      [
        section({ id: "people", titleI18nKey: "people_title", subtitleI18nKey: "people_subtitle" }),
        section({
          id: "shared",
          titleI18nKey: "shared_title",
          subtitleI18nKey: "shared_subtitle",
          tabOf: "people",
        }),
      ]
    );
    expect(headings.people).toEqual({ title: "people_title", subtitle: "people_subtitle" });
    expect(headings.shared).toEqual({ title: "people_title", subtitle: "shared_subtitle" });
  });

  it("returns nothing for a section no extension targets", () => {
    expect(adminSectionTabsFor("promos", new Set())).toEqual([]);
    expect(adminSectionTabsFor("", new Set())).toEqual([]);
  });
});
