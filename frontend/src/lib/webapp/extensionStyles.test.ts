import { afterEach, describe, expect, it, vi } from "vitest";

type FakeLink = {
  onerror?: () => void;
  removeAttribute?: (key: string) => void;
  rel: string;
  href: string;
  dataset: Record<string, string>;
  remove: () => void;
};

function fakeDocument() {
  const head: FakeLink[] = [];
  vi.stubGlobal("document", {
    head: { appendChild: (link: FakeLink) => head.push(link) },
    createElement: () => {
      const link: FakeLink = {
        rel: "",
        href: "",
        dataset: {},
        remove: () => head.splice(head.indexOf(link), 1),
      };
      return link;
    },
  });
  return head;
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.resetModules();
});

describe("customer plugin stylesheets", () => {
  it("shares one link between slots and keeps it for the next visit", async () => {
    const head = fakeDocument();
    const { retainExtensionStyles } = await import("./extensionStyles");
    const css = "/api/extensions/assets/sample/aaaa/style.css";
    const first = retainExtensionStyles([css]);
    const second = retainExtensionStyles([css, css]);
    expect(head.map((link) => link.href)).toEqual([css]);
    first();
    second();
    second();
    // Every slot left the section: the stylesheet stays parsed for the return.
    expect(head).toHaveLength(1);
    retainExtensionStyles([css]);
    expect(head).toHaveLength(1);
  });

  it("drops stylesheets of releases that left the runtime list", async () => {
    const head = fakeDocument();
    const { pruneExtensionStyles, retainExtensionStyles } = await import("./extensionStyles");
    const old = "/api/extensions/assets/sample/aaaa/style.css";
    const next = "/api/extensions/assets/sample/bbbb/style.css";
    retainExtensionStyles([old])();
    const inUse = retainExtensionStyles([next]);
    pruneExtensionStyles([]);
    expect(head.map((link) => link.href)).toEqual([next]);
    inUse();
    expect(head).toHaveLength(0);
  });

  it("retries a failed shared link once, without reloading successful styles", async () => {
    const head = fakeDocument();
    const { retainExtensionStyles, pruneExtensionStyles } = await import("./extensionStyles");
    const styles = ["/sample/nested/theme.css", "/sample/styles.css"];
    const release = retainExtensionStyles(styles);
    const other = retainExtensionStyles(styles);
    const clear = vi.fn();
    head[0].removeAttribute = clear;
    head[1].removeAttribute = vi.fn();
    head[0].onerror?.();
    pruneExtensionStyles(styles);
    pruneExtensionStyles(styles);
    expect(clear).toHaveBeenCalledExactlyOnceWith("href");
    expect(head[1].removeAttribute).not.toHaveBeenCalled();
    release();
    expect(head).toHaveLength(2);
    other();
    pruneExtensionStyles([]);
    expect(head).toHaveLength(0);
  });

  it("lets a failing view remove a stylesheet nobody else uses", async () => {
    const head = fakeDocument();
    const { retainExtensionStyles } = await import("./extensionStyles");
    const css = "/api/extensions/assets/sample/aaaa/style.css";
    const healthy = retainExtensionStyles([css]);
    const failing = retainExtensionStyles([css]);
    failing(true);
    expect(head).toHaveLength(1);
    healthy(true);
    expect(head).toHaveLength(0);
  });
});
