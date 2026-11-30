import { describe, expect, it } from "vitest";

import { addableSquadOptions, tributeEnabled, tributeSectionVisible } from "./tariffEditorTabUtils";
import type { TariffsStore } from "$lib/admin/stores/tariffsStore";

function store(enabled: boolean): TariffsStore {
  return {
    providerCurrencySupport: [{ id: "tribute", enabled }],
  } as unknown as TariffsStore;
}

const emptyDraft = {
  tributeLink: "",
  tributeSubscriptionId: "",
  periodRows: [{ months: 1, tribute_link: "", tribute_subscription_id: "", tribute_period_id: "" }],
  topupRows: [{ gb: 10, tribute_product_id: "", tribute_product_link: "" }],
  premiumTopupRows: [],
  trafficRows: [],
};

describe("tributeSectionVisible", () => {
  it("follows the provider while the tariff carries no mapping", () => {
    expect(tributeEnabled(store(true))).toBe(true);
    expect(tributeSectionVisible(store(true), emptyDraft)).toBe(true);
    expect(tributeSectionVisible(store(false), emptyDraft)).toBe(false);
  });

  it("keeps a leftover period binding reachable after the provider is off", () => {
    // Hiding it left the value in the payload with no field to clear it in,
    // and the backend refuses the whole catalog over a half-filled binding.
    const draft = {
      ...emptyDraft,
      periodRows: [
        { months: 1, tribute_link: "", tribute_subscription_id: "", tribute_period_id: 1001 },
      ],
    };

    expect(tributeSectionVisible(store(false), draft)).toBe(true);
  });

  it("keeps a leftover product binding reachable after the provider is off", () => {
    const draft = {
      ...emptyDraft,
      premiumTopupRows: [{ gb: 50, tribute_product_id: 501, tribute_product_link: "" }],
    };

    expect(tributeSectionVisible(store(false), draft)).toBe(true);
  });

  it("keeps a tariff-level subscription reachable after the provider is off", () => {
    const draft = { ...emptyDraft, tributeLink: "https://web.tribute.tg/s/11Pv" };

    expect(tributeSectionVisible(store(false), draft)).toBe(true);
  });

  it("survives a draft without row arrays", () => {
    expect(tributeSectionVisible(store(false), {})).toBe(false);
    expect(tributeSectionVisible(store(false), null)).toBe(false);
  });
});

describe("addableSquadOptions", () => {
  const squads = [
    { uuid: "base-ru", name: "Base RU" },
    { uuid: "base-eu", name: "Base EU" },
    { uuid: "premium-eu", name: "Premium EU" },
  ];

  it("leaves out squads that are already added", () => {
    expect(addableSquadOptions(squads, ["base-ru"])).toEqual([
      { value: "base-eu", label: "Base EU" },
      { value: "premium-eu", label: "Premium EU" },
    ]);
  });

  it("reads the comma-separated draft value and padded uuids", () => {
    expect(addableSquadOptions(squads, " base-eu ,premium-eu")).toEqual([
      { value: "base-ru", label: "Base RU" },
    ]);
  });

  it("offers every squad while none is added and nothing once all are", () => {
    expect(addableSquadOptions(squads, [])).toHaveLength(3);
    expect(addableSquadOptions(squads, undefined)).toHaveLength(3);
    expect(addableSquadOptions(squads, ["base-ru", "base-eu", "premium-eu"])).toEqual([]);
  });
});
