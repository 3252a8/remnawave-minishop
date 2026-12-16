import { describe, expect, it } from "vitest";

import { defaultCheckoutLayout, type CheckoutLayout } from "$lib/checkout/layout";
import {
  saveAsOwnCheckoutLayout,
  type AdminApi,
  type CheckoutLayoutItem,
} from "./checkoutLayoutsApi";
import { createOwnVersion } from "./checkoutOwnVersion.svelte";

type Call = { method: string; path: string; body: Record<string, unknown> | null };

const NAME = { ru: "Призма — копия", en: "Призма — копия" };

function item(key: string, layout: CheckoutLayout = defaultCheckoutLayout()) {
  return {
    key,
    name: NAME,
    builtin: false,
    based_on: "prism",
    updated_at: null,
    state: "ok" as const,
    layout,
  };
}

/** A server that makes `prism-copy`; `refuse` names the requests it answers with an error. */
function fakeServer(refuse: string[] = []) {
  const calls: Call[] = [];
  const api = async (path: string, options?: RequestInit) => {
    const method = options?.method || "GET";
    const body = options?.body
      ? (JSON.parse(String(options.body)) as Record<string, unknown>)
      : null;
    calls.push({ method, path, body });
    if (refuse.includes(`${method} ${path}`))
      return { ok: false, error: "checkout_layout_invalid" };
    if (method === "POST") return { ok: true, item: item("prism-copy") };
    if (method === "PUT" && path.endsWith("/active")) return { ok: true, active_key: body?.key };
    if (method === "PUT")
      return { ok: true, item: item("prism-copy", body?.layout as CheckoutLayout) };
    return { ok: true };
  };
  return { api: api as unknown as AdminApi, calls };
}

const builtin: CheckoutLayoutItem = {
  ...item("prism"),
  name: { en: "Prism" },
  builtin: true,
  based_on: null,
  layout: { ...defaultCheckoutLayout(), key: "prism" },
};
const changed: CheckoutLayout = { ...builtin.layout, name: NAME, flow: "steps" };

describe("a built-in saved as the shop's own template", () => {
  it("is copied, then written with the changes, under the new key and its base", async () => {
    const { api, calls } = fakeServer();
    const saved = await saveAsOwnCheckoutLayout(api, "prism", changed, NAME);
    expect(calls.map(({ method, path }) => `${method} ${path}`)).toEqual([
      "POST /admin/checkout-layouts",
      "PUT /admin/checkout-layouts/prism-copy",
    ]);
    expect(calls[0].body).toEqual({ based_on: "prism", name: NAME });
    expect(calls[1].body?.layout).toMatchObject({
      key: "prism-copy",
      based_on: "prism",
      name: NAME,
      flow: "steps",
    });
    expect(saved.key).toBe("prism-copy");
  });

  it("leaves no copy behind when the server does not take the changes", async () => {
    const { api, calls } = fakeServer(["PUT /admin/checkout-layouts/prism-copy"]);
    await expect(saveAsOwnCheckoutLayout(api, "prism", changed, NAME)).rejects.toMatchObject({
      error: "checkout_layout_invalid",
    });
    expect(calls.at(-1)).toMatchObject({
      method: "DELETE",
      path: "/admin/checkout-layouts/prism-copy",
    });
  });

  it("takes the built-in's place in the shop, and gives it back", async () => {
    const { api, calls } = fakeServer();
    const shown: (string | null)[] = [];
    const own = createOwnVersion({
      api: () => api,
      active: () => "prism",
      nameOf: (key) => key,
      onactive: (key) => shown.push(key),
    });
    let made: CheckoutLayoutItem | null = null;
    await own.make(builtin, changed, NAME, (saved) => (made = saved));
    expect(made).toMatchObject({ key: "prism-copy" });
    expect(own.madeFrom?.key).toBe("prism");
    expect(own.result).toEqual({ kind: "active" });
    expect(calls.at(-1)?.body).toEqual({ key: "prism-copy" });

    await own.show("classic", { kind: "restored" });
    // Classic is the shop without a template.
    expect(calls.at(-1)?.body).toEqual({ key: null });
    expect(shown).toEqual(["prism-copy", null]);
    expect(own.result).toEqual({ kind: "restored" });
    own.reset();
    expect(own.madeFrom).toBeNull();
    expect(own.result).toBeNull();
  });

  it("leaves another template in the shop, and says when the shop did not switch", async () => {
    const kept = fakeServer();
    const other = createOwnVersion({
      api: () => kept.api,
      active: () => "showcase",
      nameOf: (key) => `«${key}»`,
      onactive: () => {},
    });
    await other.make(builtin, changed, NAME, () => {});
    expect(other.result).toEqual({ kind: "kept", shown: "«showcase»" });
    expect(kept.calls.some(({ path }) => path.endsWith("/active"))).toBe(false);

    const refused = fakeServer(["PUT /admin/checkout-layouts/active"]);
    const failed = createOwnVersion({
      api: () => refused.api,
      active: () => "prism",
      nameOf: (key) => key,
      onactive: () => {},
    });
    await failed.make(builtin, changed, NAME, () => {});
    expect(failed.result).toEqual({ kind: "unactivated" });
  });
});
