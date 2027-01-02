import { QueryClient } from "@tanstack/svelte-query";
import { describe, expect, it, vi } from "vitest";
import type { ApiClient } from "../../webapp/publicApi";
import { createHealthStore } from "./healthStore";

function makeStore(answers: string[][]) {
  const api = vi.fn(async () => ({
    ok: true,
    alerts: (answers.shift() ?? []).map((key) => ({
      id: key,
      severity: "warning",
      message_key: key,
      params: {},
      sections: ["tariffs"],
    })),
  }));
  const store = createHealthStore({
    api: api as unknown as ApiClient["api"],
    queryClient: new QueryClient(),
  });
  return { api, store, keys: () => store.alerts.map((alert) => alert.message_key) };
}

describe("the problems the server reports", () => {
  it("are asked for again after a change, without the checks of the network", async () => {
    const { api, store, keys } = makeStore([["family_access_no_places"], []]);
    await store.loadHealth();
    await store.loadHealth();
    expect(keys()).toEqual(["family_access_no_places"]);
    expect(api).toHaveBeenCalledTimes(1);

    await store.loadHealth({ changed: true });
    expect(keys()).toEqual([]);
    expect(api.mock.calls).toEqual([["/admin/health"], ["/admin/health"]]);
  });
});
