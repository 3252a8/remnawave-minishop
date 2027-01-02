import { afterEach, describe, expect, it, vi } from "vitest";

import { captureAdvertising } from "./advertising.js";

/** The request the cabinet sends for a page opened by this address. */
async function sent(search: string, hash = ""): Promise<{ path: string; code?: string }> {
  vi.stubGlobal("window", {
    location: { href: `https://shop.example.com/${search}${hash}`, hash },
    history: { state: null, replaceState: vi.fn() },
  });
  const api = vi.fn().mockResolvedValue({ ok: false });
  await captureAdvertising(api);
  const [path, options] = api.mock.calls[0] as [string, { body?: string }];
  return { path, ...(options.body ? { code: JSON.parse(options.body).code } : {}) };
}

describe("advertising codes in a link", () => {
  afterEach(() => vi.unstubAllGlobals());

  it.each(["family", "family_sale"])("still counts the shop's own code %s", async (code) => {
    expect(await sent(`?startapp=${code}`)).toEqual({ path: "/advertising/capture", code });
  });

  it.each(["page_family", `family_${"F".repeat(43)}`])(
    "does not take %s for an advertisement",
    async (value) => {
      const passive = { path: "/advertising/context" };
      expect(await sent(`?startapp=${value}`)).toEqual(passive);
      expect(await sent("", `#tgWebAppStartParam=${value}`)).toEqual(passive);
      expect(await sent("", `#tgWebAppData=${encodeURIComponent(`start_param=${value}`)}`)).toEqual(
        passive
      );
    }
  );
});
