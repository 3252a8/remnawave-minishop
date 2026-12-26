import { describe, expect, it, vi } from "vitest";

import { makeBillingStore } from "./billingStoreTestSupport.js";

function serverFailure(status: number, payload: unknown): Error {
  return Object.assign(new Error("service_unavailable"), { status, payload });
}

describe("billingStore failure texts", () => {
  it("translates a failed tariff option load instead of the client's error text", async () => {
    const { store, deps } = makeBillingStore({
      billing: { fetchTariffChangeOptions: vi.fn().mockRejectedValue(serverFailure(502, {})) },
    });

    await store.loadTariffChangeOptions();

    expect(deps.showToast).toHaveBeenCalledWith("wa_tariff_options_failed");
    expect(deps.showToast).not.toHaveBeenCalledWith("service_unavailable");
  });

  it("shows the common text when top-up options cannot reach the server", async () => {
    const { store, deps } = makeBillingStore({
      billing: { fetchTopupOptions: vi.fn().mockRejectedValue(new TypeError("Failed to fetch")) },
    });

    await store.loadTopupOptions("regular");

    expect(deps.showToast).toHaveBeenCalledWith("wa_network_error");
  });

  it("translates a refused tariff change instead of the English server phrase", async () => {
    const { store, deps } = makeBillingStore({
      billing: {
        postTariffChange: vi.fn().mockResolvedValue({
          ok: false,
          error: "change_failed",
          message: "Tariff change failed",
        }),
      },
    });
    store.update((s) => ({
      ...s,
      selectedChangeTarget: { tariff_key: "plus" } as unknown as NonNullable<
        typeof s.selectedChangeTarget
      >,
      selectedChangeAction: { mode: "recalc_days", kind: "now" },
    }));

    await store.applyTariffChange();

    expect(deps.showToast).toHaveBeenCalledWith("wa_tariff_change_failed");
  });

  it("explains that the remaining days are worth no traffic", async () => {
    const { store, deps } = makeBillingStore({
      billing: {
        postTariffChange: vi.fn().mockResolvedValue({
          ok: false,
          error: "tariff_change_grants_no_traffic",
          message: "The rest of the subscription is worth less than 1 GB on this tariff",
        }),
      },
    });
    store.update((s) => ({
      ...s,
      selectedChangeTarget: { tariff_key: "traffic" } as unknown as NonNullable<
        typeof s.selectedChangeTarget
      >,
      selectedChangeAction: { mode: "convert_days_to_gb", kind: "free" },
    }));

    await store.applyTariffChange();

    expect(deps.showToast).toHaveBeenCalledWith("wa_tariff_change_grants_no_traffic");
  });

  it("explains why device packages are unavailable with the devices screen text", async () => {
    const { store, deps } = makeBillingStore({
      billing: {
        fetchDeviceTopupOptions: vi.fn().mockResolvedValue({
          ok: false,
          error: "device_topup_trial_subscription",
          message: "Device top-up is not available",
        }),
      },
    });

    await store.loadDeviceTopupOptions();

    expect(deps.showToast).toHaveBeenCalledWith("wa_device_topup_unavailable_trial_subscription");
  });
});
