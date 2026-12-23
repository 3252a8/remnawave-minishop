import { describe, expect, it, vi } from "vitest";
import { SUPPORT_HELP_CHANGED_EVENT } from "../supportHelpEvent";
import { createSupportHelpStore } from "./supportHelpStore.svelte";

const response = {
  ok: true,
  topics: [{ id: "connect", title: "Connecting", icon: "Plug" }],
  articles: [{ slug: "guides/ios", title: "iOS", topic: "connect", action: "none", text: "x" }],
};
const create = (api: unknown) => createSupportHelpStore(api as never);

describe("support help store", () => {
  it("asks for the help once and shares the pending request", async () => {
    const api = vi.fn().mockResolvedValue(response);
    const store = create(api);
    expect(store.help).toBeNull();
    await Promise.all([store.load(), store.load()]);
    await store.load();
    expect(api).toHaveBeenCalledTimes(1);
    expect(api).toHaveBeenCalledWith("/support/help");
    expect(store.help?.articles).toHaveLength(1);
  });

  it("works without the help after a failure and asks again on the next visit", async () => {
    const api = vi.fn().mockRejectedValueOnce(new Error("down")).mockResolvedValue(response);
    const store = create(api);
    await store.load();
    expect(store.help).toEqual({ topics: [], articles: [] });
    await store.load();
    expect(store.help?.topics).toHaveLength(1);
  });

  it("keeps read articles and retries a failed one", async () => {
    const api = vi
      .fn()
      .mockRejectedValueOnce(new Error("down"))
      .mockResolvedValue({ ok: true, markdown: "# iOS" });
    const store = create(api);
    await store.loadArticle("guides/ios");
    expect(store.articleBody("guides/ios")).toEqual({ failed: true });
    await Promise.all([store.loadArticle("guides/ios"), store.loadArticle("guides/ios")]);
    await store.loadArticle("guides/ios");
    expect(store.articleBody("guides/ios")).toEqual({ markdown: "# iOS" });
    expect(api).toHaveBeenCalledTimes(2);
    expect(api).toHaveBeenLastCalledWith("/documents/guides/ios");
  });

  it("ignores an old article response after a newer revision has loaded", async () => {
    const page = new EventTarget();
    vi.stubGlobal("window", page);
    try {
      let finish: (value: unknown) => void = () => {};
      const api = vi
        .fn()
        .mockImplementationOnce(() => new Promise((resolve) => (finish = resolve)))
        .mockResolvedValue({ ok: true, markdown: "New" });
      const store = create(api);
      const old = store.loadArticle("guides/ios");
      await Promise.resolve();
      page.dispatchEvent(new CustomEvent(SUPPORT_HELP_CHANGED_EVENT));
      const current = store.loadArticle("guides/ios");
      expect(current).not.toBe(old);
      await current;
      finish({ ok: true, markdown: "Old" });
      await old;
      expect(store.articleBody("guides/ios")).toEqual({ markdown: "New" });
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("tells the shop whom an article helped and keeps a failure to itself", async () => {
    const api = vi.fn().mockResolvedValueOnce({ ok: true }).mockRejectedValue(new Error("down"));
    const store = create(api);
    await store.markHelped("guides/ios");
    expect(api).toHaveBeenLastCalledWith("/support/help/helped", {
      method: "POST",
      body: JSON.stringify({ slug: "guides/ios" }),
      background: true,
    });
    await expect(store.markHelped("guides/ios")).resolves.toBeUndefined();
  });

  it("forgets everything when the owner changes the help, late answers included", async () => {
    const page = new EventTarget();
    vi.stubGlobal("window", page);
    let answer: (value: unknown) => void = () => {};
    const api = vi
      .fn()
      .mockImplementationOnce(() => new Promise((resolve) => (answer = resolve)))
      .mockResolvedValue({ ...response, articles: [], topics: [] });
    const store = create(api);
    const first = store.load();
    await Promise.resolve();
    page.dispatchEvent(new CustomEvent(SUPPORT_HELP_CHANGED_EVENT));
    expect(store.revision).toBe(1);
    const second = store.load();
    answer(response);
    await Promise.all([first, second]);
    expect(store.help).toEqual({ topics: [], articles: [] });
    vi.unstubAllGlobals();
  });
});
