import { describe, expect, it, vi } from "vitest";

import { createTariffsStore, type Tariff, type TariffsCatalog } from "./tariffsStore.svelte";

type MakeStoreOptions = {
  onTariffsSaved?: (catalog: TariffsCatalog) => void | Promise<void>;
};

function makeStore(api = vi.fn(), options: MakeStoreOptions = {}) {
  const toasts: string[] = [];
  const store = createTariffsStore({
    api,
    onTariffsSaved: options.onTariffsSaved,
    flash: (message) => toasts.push(message),
    at: (key: string) => key,
  });
  return { api, store, toasts };
}

function periodTariff(overrides: Record<string, unknown> = {}): Tariff {
  return {
    key: "standard",
    names: { ru: "Standard", en: "Standard" },
    descriptions: { ru: "Base tariff" },
    billing_model: "period",
    enabled: true,
    monthly_gb: 500,
    enabled_periods: [1, 3],
    prices_rub: { 1: 200, 3: 600 },
    prices_stars: { 1: 100, 3: 250 },
    squad_uuids: ["base-squad"],
    ...overrides,
  } as unknown as Tariff;
}

function catalog(tariffs: Tariff[]): TariffsCatalog {
  return {
    default_tariff: "standard",
    default_currency: "rub",
    topup_packages_default: { rub: [], stars: [] },
    tariffs,
  } as unknown as TariffsCatalog;
}

type TransientPrices = Record<string, unknown>;

function transientPrices(amount: number): TransientPrices {
  const transient: TransientPrices = { provider: { amount }, handler: () => {} };
  transient.self = transient;
  return transient;
}

describe("tariffsStore", () => {
  it("rejects a squad shared by base and premium access", async () => {
    const { api, store, toasts } = makeStore();
    const tariff = periodTariff({
      squad_uuids: ["base-squad", "shared-squad"],
      premium_squad_uuids: ["shared-squad"],
    });
    store.updateState({ tariffsCatalog: catalog([tariff]) });

    store.openEditTariff(tariff);
    await store.saveTariffDraft();

    expect(api).not.toHaveBeenCalled();
    expect(toasts).toEqual(["tariff_error_squad_overlap"]);
  });

  it("refreshes the dry-run report after applying safe tariff bindings", async () => {
    const appliedReport = {
      ok: true,
      dry_run: false,
      scanned: 3,
      healthy: 1,
      candidates: 2,
      applied: 2,
      unresolved: 0,
      generated_at: "2026-07-30T00:00:00Z",
      items_truncated: false,
      items: [],
    };
    const refreshedReport = {
      ...appliedReport,
      dry_run: true,
      healthy: 3,
      candidates: 0,
      applied: 0,
    };
    const api = vi.fn().mockResolvedValueOnce(appliedReport).mockResolvedValueOnce(refreshedReport);
    const { store, toasts } = makeStore(api);

    await store.applyTariffReconciliation();

    expect(api).toHaveBeenNthCalledWith(1, "/admin/tariffs/reconciliation", {
      method: "POST",
      body: JSON.stringify({ apply: true }),
    });
    expect(api).toHaveBeenNthCalledWith(2, "/admin/tariffs/reconciliation");
    expect(store.tariffReconciliation).toMatchObject({
      dry_run: true,
      healthy: 3,
      candidates: 0,
    });
    expect(toasts).toEqual(["tariff_reconciliation_applied"]);
  });

  it("persists edited period price and regular traffic limit for an existing tariff", async () => {
    const originalTariff = periodTariff();
    const onTariffsSaved = vi.fn().mockResolvedValue(undefined);
    const api = vi.fn(async (_path, options = {}) => {
      const body = JSON.parse(options.body);
      return {
        ok: true,
        exists: true,
        path: "data/tariffs.json",
        provider_currency_support: [],
        catalog: body.catalog,
      };
    });
    const { store, toasts } = makeStore(api, { onTariffsSaved });
    store.updateState({ tariffsCatalog: catalog([originalTariff]) });

    store.openEditTariff(originalTariff);
    store.updateDraftField("monthly_gb", "750");
    store.updateDraftRow("periodRows", 0, { rub: "250" });
    await store.saveTariffDraft();

    expect(api).toHaveBeenCalledWith("/admin/tariffs", {
      method: "PUT",
      body: expect.any(String),
    });
    const body = JSON.parse(api.mock.calls[0][1].body);
    expect(body.catalog.tariffs).toHaveLength(1);
    expect(body.catalog.tariffs[0]).toMatchObject({
      key: "standard",
      monthly_gb: 750,
      prices_rub: { 30: 250, 90: 600 },
    });
    expect(store.tariffsCatalog.tariffs[0]).toMatchObject({
      monthly_gb: 750,
      prices_rub: { 30: 250, 90: 600 },
    });
    expect(store.tariffEditorOpen).toBe(false);
    expect(onTariffsSaved).toHaveBeenCalledWith(body.catalog);
    expect(toasts).toEqual(["tariff_saved"]);
  });

  it("preserves the previous key as an alias when a tariff is renamed", async () => {
    const originalTariff = periodTariff({ key: "old-key" });
    const api = vi.fn(async (_path, options = {}) => {
      const body = JSON.parse(options.body);
      return {
        ok: true,
        exists: true,
        path: "data/tariffs.json",
        provider_currency_support: [],
        catalog: body.catalog,
      };
    });
    const { store } = makeStore(api);
    store.updateState({
      tariffsCatalog: {
        ...catalog([originalTariff]),
        default_tariff: "old-key",
        referral_welcome_bonus_tariff: "old-key",
      },
    });

    store.openEditTariff(originalTariff);
    store.updateDraftField("key", "current");
    await store.saveTariffDraft();

    const body = JSON.parse(api.mock.calls[0][1].body);
    expect(body.catalog.default_tariff).toBe("current");
    expect(body.catalog.referral_welcome_bonus_tariff).toBe("current");
    expect(body.catalog.tariffs[0]).toMatchObject({
      key: "current",
      legacy_keys: ["old-key"],
    });
  });

  it("persists a dedicated referral welcome tariff", async () => {
    const api = vi.fn(async (_path, options = {}) => {
      const body = JSON.parse(options.body);
      return {
        ok: true,
        exists: true,
        path: "data/tariffs.json",
        provider_currency_support: [],
        catalog: body.catalog,
      };
    });
    const { store, toasts } = makeStore(api);
    const standard = periodTariff();
    const starter = periodTariff({ key: "starter" });
    store.updateState({ tariffsCatalog: catalog([standard, starter]) });

    await store.setReferralWelcomeBonusTariff("starter");

    const body = JSON.parse(api.mock.calls[0][1].body);
    expect(body.catalog.referral_welcome_bonus_tariff).toBe("starter");
    expect(store.tariffsCatalog.referral_welcome_bonus_tariff).toBe("starter");
    expect(toasts).toEqual(["tariff_referral_welcome_updated"]);
  });

  it("persists the reordered catalog when a tariff is moved", async () => {
    const api = vi.fn(async (_path, options = {}) => {
      const body = JSON.parse(options.body);
      return {
        ok: true,
        exists: true,
        path: "data/tariffs.json",
        provider_currency_support: [],
        catalog: body.catalog,
      };
    });
    const { store, toasts } = makeStore(api);
    const first = periodTariff();
    const second = periodTariff({ key: "premium" });
    const third = periodTariff({ key: "family" });
    store.updateState({ tariffsCatalog: catalog([first, second, third]) });

    await store.moveTariff(2, 0);

    expect(api).toHaveBeenCalledWith("/admin/tariffs", {
      method: "PUT",
      body: expect.any(String),
    });
    const body = JSON.parse(api.mock.calls[0][1].body);
    expect(body.catalog.tariffs.map((tariff: Tariff) => tariff.key)).toEqual([
      "family",
      "standard",
      "premium",
    ]);
    expect(store.tariffsCatalog.tariffs.map((tariff) => tariff.key)).toEqual([
      "family",
      "standard",
      "premium",
    ]);
    expect(toasts).toEqual(["tariff_order_updated"]);
  });

  it("reports a tariff save that the panel rejects with a 503", async () => {
    const api = vi.fn(async () => {
      throw Object.assign(new Error("service_unavailable"), {
        status: 503,
        payload: { ok: false, error: "panel_unavailable" },
      });
    });
    const { store, toasts } = makeStore(api);
    store.updateState({ tariffsCatalog: catalog([periodTariff(), periodTariff({ key: "b" })]) });

    await store.moveTariff(1, 0);

    expect(toasts).toEqual(["error_panel_service_unavailable"]);
    expect(store.tariffsSaving).toBe(false);
  });

  it("ignores tariff moves with out-of-range or identical indices", async () => {
    const api = vi.fn();
    const { store } = makeStore(api);
    store.updateState({ tariffsCatalog: catalog([periodTariff(), periodTariff({ key: "b" })]) });

    await store.moveTariff(0, 0);
    await store.moveTariff(-1, 1);
    await store.moveTariff(0, 2);

    expect(api).not.toHaveBeenCalled();
  });

  it("persists HWID package rows even when transient UI data is not cloneable", async () => {
    const api = vi.fn(async (_path, options = {}) => {
      const body = JSON.parse(options.body);
      return {
        ok: true,
        exists: true,
        path: "data/tariffs.json",
        provider_currency_support: [],
        catalog: body.catalog,
      };
    });
    const { store } = makeStore(api);
    store.updateState({ tariffsCatalog: catalog([periodTariff()]) });

    store.openEditTariff(periodTariff());
    store.addDraftRow("hwidRows", {
      count: "2",
      price: "99",
      stars: "50",
      traffic_bonus_gb: "15",
      prices: transientPrices(99),
    });
    await store.saveTariffDraft();

    expect(api).toHaveBeenCalledWith("/admin/tariffs", {
      method: "PUT",
      body: expect.any(String),
    });
    const body = JSON.parse(api.mock.calls[0][1].body);
    expect(body.catalog.tariffs[0].hwid_device_packages).toEqual({
      rub: [
        {
          count: 2,
          period_unit: "day",
          price: 99,
          traffic_bonus_gb: 15,
          prices: { provider: { amount: 99 } },
        },
      ],
      stars: [{ count: 2, price: 50, traffic_bonus_gb: 15 }],
    });
  });

  it("persists topup and premium package rows with transient pricing metadata", async () => {
    const api = vi.fn(async (_path, options = {}) => {
      const body = JSON.parse(options.body);
      return {
        ok: true,
        exists: true,
        path: "data/tariffs.json",
        provider_currency_support: [],
        catalog: body.catalog,
      };
    });
    const { store } = makeStore(api);
    const tariff = periodTariff({ premium_squad_uuids: ["premium-squad"] });
    store.updateState({ tariffsCatalog: catalog([tariff]) });

    store.openEditTariff(tariff);
    store.addDraftRow("topupRows", {
      gb: "20",
      price: "150",
      stars: "75",
      prices: transientPrices(150),
      stars_prices: transientPrices(75),
    });
    store.addDraftRow("premiumTopupRows", {
      gb: "30",
      price: "250",
      stars: "125",
      prices: transientPrices(250),
      stars_prices: transientPrices(125),
    });
    await store.saveTariffDraft();

    expect(api).toHaveBeenCalledWith("/admin/tariffs", {
      method: "PUT",
      body: expect.any(String),
    });
    const body = JSON.parse(api.mock.calls[0][1].body);
    expect(body.catalog.tariffs[0].topup_packages).toEqual({
      rub: [{ gb: 20, price: 150, prices: { provider: { amount: 150 } } }],
      stars: [{ gb: 20, price: 75, prices: { provider: { amount: 75 } } }],
    });
    expect(body.catalog.tariffs[0].premium_topup_packages).toEqual({
      rub: [{ gb: 30, price: 250, prices: { provider: { amount: 250 } } }],
      stars: [{ gb: 30, price: 125, prices: { provider: { amount: 125 } } }],
    });
  });

  it("persists traffic package rows with transient pricing metadata", async () => {
    const api = vi.fn(async (_path, options = {}) => {
      const body = JSON.parse(options.body);
      return {
        ok: true,
        exists: true,
        path: "data/tariffs.json",
        provider_currency_support: [],
        catalog: body.catalog,
      };
    });
    const { store } = makeStore(api);
    const trafficTariff = periodTariff({
      key: "traffic",
      billing_model: "traffic",
      traffic_packages: { rub: [], stars: [] },
    });
    store.updateState({ tariffsCatalog: catalog([trafficTariff]) });

    store.openEditTariff(trafficTariff);
    store.addDraftRow("trafficRows", {
      gb: "100",
      price: "399",
      stars: "199",
      prices: transientPrices(399),
      stars_prices: transientPrices(199),
    });
    await store.saveTariffDraft();

    expect(api).toHaveBeenCalledWith("/admin/tariffs", {
      method: "PUT",
      body: expect.any(String),
    });
    const body = JSON.parse(api.mock.calls[0][1].body);
    expect(body.catalog.tariffs[0].traffic_packages).toEqual({
      rub: [{ gb: 100, price: 399, prices: { provider: { amount: 399 } } }],
      stars: [{ gb: 100, price: 199, prices: { provider: { amount: 199 } } }],
    });
  });
});
