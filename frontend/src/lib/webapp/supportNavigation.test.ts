import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createSupportNavigation } from "./supportNavigation.svelte";

/** The browser's history as far as the section uses it. */
function page(path: string) {
  const entries: { path: string; state: unknown }[] = [{ path, state: null }];
  let index = 0;
  return {
    entries,
    window: {
      location: {
        protocol: "https:",
        search: "",
        hash: "",
        get pathname() {
          return entries[index].path;
        },
      },
      history: {
        get state() {
          return entries[index].state;
        },
        pushState(state: unknown, _: string, next: string) {
          entries.splice(index + 1, entries.length, { path: next, state });
          index += 1;
        },
        replaceState(state: unknown, _: string, next: string) {
          entries[index] = { path: next, state };
        },
        back() {
          index = Math.max(0, index - 1);
        },
      },
      scrollTo: () => {},
    },
  };
}

let browser: ReturnType<typeof page>;
const open = (path: string) => {
  browser = page(path);
  vi.stubGlobal("window", browser.window);
  const navigation = createSupportNavigation(() => "");
  navigation.sync();
  return navigation;
};
beforeEach(() => vi.unstubAllGlobals());
afterEach(() => vi.unstubAllGlobals());

describe("support navigation", () => {
  it("leads from a shared article up to the section, not back to the article", () => {
    const navigation = open("/support/help/install");
    navigation.back({ name: "topic", id: "connect" });
    expect(navigation.view).toEqual({ name: "topic", id: "connect" });
    navigation.back();
    navigation.sync();
    expect(navigation.view).toEqual({ name: "home" });
    expect(browser.entries.map((entry) => entry.path)).toEqual(["/support"]);
  });

  it("walks back through what the customer opened", () => {
    const navigation = open("/support");
    navigation.open({ name: "topic", id: "connect" });
    navigation.open({ name: "article", slug: "install" });
    navigation.back({ name: "topic", id: "other" });
    navigation.sync();
    expect(navigation.view).toEqual({ name: "topic", id: "connect" });
    navigation.back();
    navigation.sync();
    expect(navigation.view).toEqual({ name: "home" });
  });
});
