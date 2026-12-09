import { describe, expect, it, vi } from "vitest";

import { createLogsStore } from "./logsStore.svelte";
import { createPaymentsStore } from "./paymentsStore.svelte";
import { createPromosStore } from "./promosStore.svelte";
import { createStatsStore } from "./statsStore.svelte";
import { createUsersStoreQueries } from "./usersStoreQueries";

const at = (key: string) => key;

function serverFailure(status: number, payload: unknown): Error {
  return Object.assign(new Error("service_unavailable"), { status, payload });
}

describe("admin load failures", () => {
  it.each([
    ["an unknown code", { ok: false, error: "stats_query_failed", message: "Stats query failed" }],
    ["a server failure", serverFailure(500, {})],
  ])("explains failed statistics with %s in the admin's language", async (_, reply) => {
    const api = vi.fn(async (path: string) => {
      if (path === "/admin/stats/panel") return { ok: true, panel: null };
      if (reply instanceof Error) throw reply;
      return reply;
    });
    const store = createStatsStore({ api: api as never, onToast: vi.fn(), at });

    await store.loadStats();

    expect(store.statsError).toBe("error_service_unavailable");
  });

  it("shows the common text when statistics cannot reach the server", async () => {
    const api = vi.fn(async (path: string) => {
      if (path === "/admin/stats/panel") return { ok: true, panel: null };
      throw new TypeError("Failed to fetch");
    });
    const store = createStatsStore({ api: api as never, onToast: vi.fn(), at });

    await store.loadStats();

    expect(store.statsError).toBe("error_network");
  });

  it("translates a failed log list instead of the English server phrase", async () => {
    const onToast = vi.fn();
    const api = vi
      .fn()
      .mockRejectedValue(
        serverFailure(500, { ok: false, error: "logs_query_failed", message: "Logs query failed" })
      );
    const store = createLogsStore({ api: api as never, at, onToast });

    await store.loadLogs();

    expect(store.logsError).toBe("load_failed");
    expect(onToast).toHaveBeenCalledWith("load_failed");
  });

  it("translates a failed payment list and shows the common text for a lost connection", async () => {
    const onToast = vi.fn();
    const api = vi
      .fn()
      .mockRejectedValueOnce(new Error("Unexpected token < in JSON"))
      .mockRejectedValueOnce(new TypeError("Failed to fetch"));
    const store = createPaymentsStore({ api: api as never, at, onToast });

    await store.loadPayments();
    await store.openPayment(7, { skipPush: true });

    expect(onToast).toHaveBeenNthCalledWith(1, "load_failed");
    expect(onToast).toHaveBeenNthCalledWith(2, "error_network");
  });

  it("explains a failed promo list with a known reason or the translated text", async () => {
    const toasts: string[] = [];
    const api = vi
      .fn()
      .mockResolvedValueOnce({ ok: false, error: "promo_query_failed", message: "Query failed" })
      .mockRejectedValueOnce(serverFailure(503, { ok: false, error: "service_unavailable" }));
    const store = createPromosStore({
      api: api as never,
      at,
      onToast: (message: string) => toasts.push(message),
    });

    await store.loadPromos();
    await store.loadPromos({ refresh: true });

    expect(toasts).toEqual(["load_failed", "error_service_unavailable"]);
  });

  it("never shows the client's own error text for a failed user load", () => {
    const { loadUserErrorMessage } = createUsersStoreQueries({
      api: vi.fn() as never,
      at,
      queryClient: null,
    });

    expect(loadUserErrorMessage(new Error("users_unavailable"))).toBe("load_failed");
    expect(loadUserErrorMessage(new TypeError("Load failed"))).toBe("error_network");
  });
});
