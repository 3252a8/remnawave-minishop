import { describe, expect, it } from "vitest";

import { defaultCheckoutLayout } from "$lib/checkout/layout";
import {
  checkoutLayoutErrorCode,
  checkoutLayoutErrorPath,
  listCheckoutLayouts,
  saveCheckoutLayout,
  type AdminApi,
} from "./checkoutLayoutsApi";

type Call = { path: string; options?: RequestInit };

function fakeApi(response: unknown, calls: Call[] = []): AdminApi {
  const api = async (path: string, options?: RequestInit) => {
    calls.push({ path, options });
    return response;
  };
  return api as unknown as AdminApi;
}

describe("checkout layouts API", () => {
  it("drops server nulls so the editor sees the contract shape", async () => {
    const layout = {
      ...defaultCheckoutLayout(),
      based_on: null,
      blocks: [{ type: "header", view: "bar", label: null, badge: null }],
    };
    const result = await listCheckoutLayouts(
      fakeApi({
        ok: true,
        active_key: null,
        layouts: [
          {
            key: "classic",
            name: { en: "Classic" },
            builtin: true,
            based_on: null,
            updated_at: null,
            layout,
          },
        ],
      })
    );
    expect(result.layouts[0].layout.blocks[0]).toEqual({ type: "header", view: "bar" });
    expect("based_on" in result.layouts[0].layout).toBe(false);
  });

  it("sends the layout to its own path and throws the server error", async () => {
    const calls: Call[] = [];
    const error = { ok: false, error: "checkout_layout_invalid", path: "blocks.2.view" };
    await expect(
      saveCheckoutLayout(fakeApi(error, calls), "my shop", defaultCheckoutLayout())
    ).rejects.toEqual(error);
    expect(calls[0].path).toBe("/admin/checkout-layouts/my%20shop");
    expect(calls[0].options?.method).toBe("PUT");
    expect(JSON.parse(String(calls[0].options?.body)).layout.key).toBe("custom");
    expect(checkoutLayoutErrorCode(error)).toBe("checkout_layout_invalid");
    expect(checkoutLayoutErrorPath(error)).toBe("blocks.2.view");
    expect(checkoutLayoutErrorPath({ detail: { path: "tariffs.pro.accent" } })).toBe(
      "tariffs.pro.accent"
    );
    // A field the schema refuses is named from the request body.
    expect(checkoutLayoutErrorPath({ path: "layout.scenarios.gift.flow" })).toBe(
      "scenarios.gift.flow"
    );
    expect(checkoutLayoutErrorPath({ path: "layout" })).toBe("layout");
    expect(checkoutLayoutErrorCode(new Error("offline"))).toBe("");
  });
});
