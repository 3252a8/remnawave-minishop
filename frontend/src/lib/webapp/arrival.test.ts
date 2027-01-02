import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const GIFT = "G".repeat(43);
const FAMILY = "F".repeat(43);

const storageOf = (saved: Map<string, string>) => ({
  getItem: (key: string) => saved.get(key) ?? null,
  setItem: (key: string, value: string) => void saved.set(key, value),
  removeItem: (key: string) => void saved.delete(key),
});
const stored = new Map<string, string>();
/** What the tab remembers until it is closed. */
const visit = new Map<string, string>();
let page = new URL("https://shop.example/");

/** The links are read when the page opens, so every case opens a page of its own. */
async function open(address: string, saved: Record<string, string> = {}) {
  vi.resetModules();
  page = new URL(address, "https://shop.example");
  for (const [key, value] of Object.entries(saved)) stored.set(key, value);
  const [arrival, gifts, family] = await Promise.all([
    import("./arrival.svelte.js"),
    import("./gifts.svelte.js"),
    import("./family.svelte.js"),
  ]);
  return { ...arrival, gifts: gifts.giftState, family: family.familyState };
}
const invitation = {
  owner_name: "Ann",
  owner_avatar_url: null,
  devices: 2,
  share_premium: false,
  conflict: "",
  own_subscription_ends_at: null,
};
const ready = {
  status: "ready",
  owned: false,
  claimed_by_me: false,
  conflict: "",
  duration_days: 30,
};

describe("what a person came for", () => {
  beforeEach(() => {
    stored.clear();
    visit.clear();
    vi.stubGlobal("localStorage", storageOf(stored));
    vi.stubGlobal("window", {
      sessionStorage: storageOf(visit),
      get location() {
        return page;
      },
      history: {
        state: null,
        replaceState: (_state: unknown, _title: string, url: URL) => (page = new URL(url)),
      },
    });
  });
  afterEach(() => vi.unstubAllGlobals());

  it("reads the link of the site, of Telegram and of a letter", async () => {
    for (const query of [`family=${FAMILY}`, `startapp=family_${FAMILY}`, `ref=family_${FAMILY}`]) {
      const { nextArrival } = await open(`/?${query}`);
      expect(nextArrival()).toEqual({ kind: "family", token: FAMILY, linked: true });
      stored.clear();
      visit.clear();
    }
    const { nextArrival } = await open(`/#tgWebAppStartParam=gift_${GIFT}`);
    expect(nextArrival()).toEqual({ kind: "gift", token: GIFT, linked: true });
  });

  it("leaves the codes of a shop that begin with the same word alone", async () => {
    const { nextArrival } = await open("/?startapp=family_sale");
    expect(nextArrival()).toBeNull();
  });

  it("asks the shop about a damaged link too, so that it says what is wrong", async () => {
    const { nextArrival } = await open("/?family=cut");
    expect(nextArrival()?.linked).toBe(true);
  });

  it("leaves the invitations of a shop that took the same word for them", async () => {
    const config = JSON.stringify({ inviteLinkPrefix: "family" });
    vi.stubGlobal("document", { getElementById: () => ({ textContent: config }) });
    const { nextArrival, family } = await open("/?family=r_Ab12Cd34E");
    expect([nextArrival(), family.token]).toEqual([null, ""]);
    const both = await open(`/?family=r_Ab12Cd34E&startapp=family_${FAMILY}`);
    expect(both.nextArrival()?.token).toBe(FAMILY);
    both.openArrival("family");
    await both.loadArrival(
      vi.fn().mockResolvedValue({ ok: true, invitation }) as never,
      both.nextArrival()!,
      "ru"
    );
    both.leaveArrival();
    expect(page.search).toBe("?family=r_Ab12Cd34E");
  });

  it("is still what the person came for after signing in through another site", async () => {
    await open(`/?family=${FAMILY}`);
    const back = await open("/?external_auth=google:ok");
    expect(back.nextArrival()).toEqual({ kind: "family", token: FAMILY, linked: true });
    expect(back.cameForArrival()).toBe(true);
    visit.clear();
    const nextVisit = await open("/");
    expect(nextVisit.nextArrival()?.linked).toBe(false);
    expect(nextVisit.cameForArrival()).toBe(false);
  });

  it("the opened link goes before what was saved earlier", async () => {
    const { nextArrival } = await open(`/?family=${FAMILY}`, { "minishop.incomingGift": GIFT });
    expect(nextArrival()?.kind).toBe("family");
  });

  it("put off: silent until tomorrow, and shown at once by the line of the cabinet", async () => {
    const state = await open(`/?family=${FAMILY}`);
    const api = vi.fn().mockResolvedValue({ ok: true, invitation });
    await state.loadArrival(api as never, state.nextArrival()!, "ru");
    expect(state.arrivalShown(false)).toBe(true);
    state.leaveArrival();
    expect(state.nextArrival()).toBeNull();
    expect([state.family.token, page.search]).toEqual([FAMILY, ""]);
    state.openArrival("family");
    expect(state.nextArrival()?.kind).toBe("family");
    expect(state.arrivalState.openings).toBe(1);

    const again = await open("/");
    expect(again.nextArrival()).toBeNull();
    const reopened = await open(`/?family=${FAMILY}`);
    expect(reopened.nextArrival()?.linked).toBe(true);
  });

  it("takes access, tells that it is done and forgets the link", async () => {
    const state = await open(`/?family=${FAMILY}`);
    const api = vi
      .fn()
      .mockResolvedValueOnce({ ok: true, invitation })
      .mockResolvedValueOnce({ ok: true });
    await state.loadArrival(api as never, state.nextArrival()!, "ru");
    const refreshed = vi.fn();
    await state.acceptArrival(api as never, refreshed);
    expect(refreshed).toHaveBeenCalledOnce();
    expect(state.arrivalState.accepted).toBe(true);
    expect(state.arrivalShown(false)).toBe(true);
    expect([state.family.token, page.search]).toEqual(["", ""]);
    state.leaveArrival();
    expect(state.arrivalShown(true)).toBe(false);
  });

  it("explains a dead link that was opened, and drops a saved one in silence", async () => {
    const dead = vi.fn().mockResolvedValue({ ok: false, error: "family_link_used" });
    const opened = await open(`/?family=${FAMILY}`);
    await opened.loadArrival(dead as never, opened.nextArrival()!, "ru");
    expect(opened.arrivalState.problem).toEqual({
      key: "wa_family_link_used",
      dead: true,
      retry: false,
    });
    expect(opened.arrivalShown(false)).toBe(true);
    expect(opened.nextArrival()).toBeNull();

    const saved = await open("/", { "minishop.incomingFamily": FAMILY });
    await saved.loadArrival(dead as never, saved.nextArrival()!, "ru");
    // Nothing is left of it: another gift or invitation opens as usual.
    expect([saved.arrivalState.current, saved.arrivalState.problem]).toEqual([null, null]);
    expect(stored.has("minishop.incomingFamily")).toBe(false);
  });

  it("a lost connection costs nobody the link, before and after the page is read", async () => {
    const state = await open(`/?gift=${GIFT}`);
    const lost = vi.fn().mockRejectedValue(new Error("network"));
    await state.loadArrival(lost as never, state.nextArrival()!, "ru");
    expect(state.arrivalStop()?.key).toBe("wa_gift_open_failed");
    const api = vi.fn().mockResolvedValue({ ok: true, gift: ready });
    await state.loadArrival(api as never, state.nextArrival()!, "ru");
    expect(state.arrivalStop()).toBeNull();
    await state.acceptArrival(lost as never, vi.fn());
    // What came stays on the page with the reason, and the same button tries again.
    expect(state.arrivalStop()).toBeNull();
    expect(state.arrivalState.problem?.key).toBe("wa_gift_activation_retry");
    expect(state.gifts.token).toBe(GIFT);
  });

  it("says who cannot take a gift and why", async () => {
    for (const [gift, key] of [
      [{ ...ready, owned: true }, "wa_gift_own"],
      [{ ...ready, status: "revoked" }, "wa_gift_unavailable"],
      [{ ...ready, status: "activated" }, "wa_gift_used"],
      [{ ...ready, conflict: "gift_tariff_conflict" }, "wa_gift_tariff_conflict"],
    ] as const) {
      stored.clear();
      const state = await open(`/?gift=${GIFT}`);
      const api = vi.fn().mockResolvedValue({ ok: true, gift });
      await state.loadArrival(api as never, state.nextArrival()!, "ru");
      expect(state.arrivalState.problem?.key).toBe(key);
      // The buyer's own link is not a gift that waits for them in the cabinet.
      expect(state.gifts.token).toBe(key === "wa_gift_tariff_conflict" ? GIFT : "");
    }
  });
});
