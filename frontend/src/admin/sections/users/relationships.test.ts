import { beforeAll, afterAll, describe, expect, it, vi } from "vitest";
import { normalizeRelationshipFilter } from "$lib/admin/userRelationships";
import type { AdminUser } from "$lib/admin/stores/usersStoreState";
import { DATASET } from "$lib/webapp/mockApi/dataset";
import { familyAdminDemoResponse } from "$lib/webapp/mockApi/familyDemo";
import { demoUserRelationships } from "$lib/webapp/mockApi/relationships";
import { demoAdminUserById, withDemoReferralSummary } from "$lib/webapp/mockApi/users";
import type { components } from "$lib/api/openapi.generated";
import { relationshipSubset } from "./relationshipFilters";
import { relationshipText } from "./relationshipText";
import en from "../../../../../locales/en.json";

const messages = en as Record<string, string>;
const at = (key: string) => messages[`admin_${key}`] ?? key;
type Graph = {
  nodes: AdminUser[];
  edges: components["schemas"]["AdminUserRelationshipEdgeOut"][];
};
let graph: Graph;

describe("the graph of connected users", () => {
  beforeAll(() => {
    vi.stubGlobal("window", { location: { search: "" } });
    graph = demoUserRelationships() as unknown as Graph;
  });
  afterAll(() => vi.unstubAllGlobals());

  it("says who of the two shares and who uses", () => {
    expect(relationshipText(at, "family", true)).toBe(
      "Shared subscription · Uses the subscription"
    );
    expect(relationshipText(at, "family", false)).toBe(
      "Shared subscription · Shares the subscription"
    );
    expect(relationshipText(at, "referral", true)).toBe("Referral · Invited");
    expect(relationshipText(at, "partner", false)).toBe("Partner · Invited by");
  });

  it("keeps the kind of the address and drops an unknown one", () => {
    expect(
      ["referral", "partner", "family", "gift", null].map(normalizeRelationshipFilter)
    ).toEqual(["referral", "partner", "family", "all", "all"]);
  });

  it("shows only the people who share access", () => {
    const shared = relationshipSubset(graph.nodes, graph.edges, "family");
    expect(shared.edges.length).toBeGreaterThan(0);
    expect(shared.edges.every((edge) => edge.kind === "family")).toBe(true);
    expect(shared.users).toHaveLength(shared.ids.size);
  });

  it("repeats the families of the demo list, without the people who have not joined", () => {
    const ids = (DATASET.adminUsers || []).map((user) => Number(user.user_id));
    const { families } = familyAdminDemoResponse(
      "/admin/family",
      new URLSearchParams(),
      ids
    ) as components["schemas"]["AdminFamiliesOut"];
    const expected = families.flatMap((family) =>
      family.members.flatMap((member) =>
        member.person ? [[family.owner.user_id, member.person.user_id]] : []
      )
    );
    expect(expected.length).toBeGreaterThan(0);
    expect(
      graph.edges.filter((edge) => edge.kind === "family").map((edge) => [edge.source, edge.target])
    ).toEqual(expected);
  });

  it("offers the graph to people who only share access, not to those without connections", () => {
    const hasGraph = (id: number) =>
      withDemoReferralSummary({ user: demoAdminUserById(id) }).has_relationships;
    const [edge] = graph.edges.filter((item) => item.kind === "family");
    expect(hasGraph(edge.source)).toBe(true);
    expect(hasGraph(edge.target)).toBe(true);
    expect(hasGraph(910370)).toBe(false);
    expect(
      graph.edges.filter(
        ({ source, target, kind }) =>
          kind === "referral" && (source === 910083 || target === 910083)
      )
    ).toHaveLength(5);
  });
});
