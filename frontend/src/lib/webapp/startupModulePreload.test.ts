import { afterEach, describe, expect, it, vi } from "vitest";

import type { UserExtensionPlugin } from "./extensionHost";
import {
  pluginModules,
  preloadStartupFiles,
  preloadWhenIdle,
  screenPluginFiles,
} from "./startupModulePreload";

const digest = "a".repeat(64);
const asset = (id: string, file: string) => `/api/extensions/assets/${id}/${digest}/${file}`;
const plugin = (id: string, targets: string[], extra: Partial<UserExtensionPlugin> = {}) =>
  ({
    id,
    digest,
    entry: asset(id, "index.js"),
    styles: [asset(id, "style.css")],
    views: targets.map((target, index) => ({ id: `v${index}`, target })),
    ...extra,
  }) as unknown as UserExtensionPlugin;

describe("screenPluginFiles", () => {
  it("takes only the plugins with a view on the first screen", () => {
    const files = screenPluginFiles(
      [
        plugin("wheel", ["user.home.status", "user.invite.codes"]),
        plugin("router", ["user.devices.card"]),
        plugin("legacy", ["user.subscription.actions"]),
      ],
      "home"
    );
    expect(files.modules).toEqual([asset("wheel", "index.js"), asset("legacy", "index.js")]);
    expect(files.styles).toEqual([asset("wheel", "style.css"), asset("legacy", "style.css")]);
    expect(screenPluginFiles([plugin("router", ["user.devices.card"])], "devices").modules).toEqual(
      [asset("router", "index.js")]
    );
  });

  it("skips a plugin whose files are not under its own versioned folder", () => {
    const cases = [
      plugin("wheel", ["user.home.status"], { entry: "/elsewhere/index.js" }),
      plugin("wheel", ["user.home.status"], { entry: asset("wheel", "%2e%2e/index.js") }),
    ];
    expect(screenPluginFiles(cases, "home")).toEqual({ modules: [], styles: [] });
    expect(pluginModules(cases)).toEqual({ modules: [], styles: [] });
  });
});

describe("preloadStartupFiles", () => {
  afterEach(() => {
    Reflect.deleteProperty(globalThis, "document");
  });

  it("adds one modulepreload and one style preload per file", () => {
    const links: Array<Record<string, string>> = [];
    Object.defineProperty(globalThis, "document", {
      configurable: true,
      value: {
        head: {
          querySelectorAll: () =>
            links.map((link) => ({ getAttribute: (name: string) => link[name] ?? null })),
          append: (link: Record<string, string>) => links.push(link),
        },
        createElement: () => ({}),
      },
    });
    const files = { modules: [asset("wheel", "index.js")], styles: [asset("wheel", "style.css")] };
    preloadStartupFiles(files);
    preloadStartupFiles(files);
    expect(links).toHaveLength(2);
    expect(links.map((link) => [link.rel, link.as ?? ""])).toEqual([
      ["modulepreload", ""],
      ["preload", "style"],
    ]);
  });
});

describe("pluginModules", () => {
  it("takes every plugin's module, without stylesheets, and skips stray files", () => {
    const stray = plugin("stray", ["user.settings.cards"], { entry: "/elsewhere/index.js" });
    expect(
      pluginModules([
        plugin("wheel", ["user.home.status"]),
        plugin("router", ["user.devices.card"]),
        stray,
      ])
    ).toEqual({ modules: [asset("wheel", "index.js"), asset("router", "index.js")], styles: [] });
  });
});

describe("preloadWhenIdle", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  function stubBrowser(connection: Record<string, unknown> | undefined) {
    const idle: Array<() => void> = [];
    const links: Array<Record<string, string>> = [];
    vi.stubGlobal("window", { requestIdleCallback: (run: () => void) => idle.push(run) });
    vi.stubGlobal("navigator", { connection });
    vi.stubGlobal("document", {
      head: {
        querySelectorAll: () => [],
        append: (link: Record<string, string>) => links.push(link),
      },
      createElement: () => ({}),
    });
    return { idle, links };
  }

  it("preloads only once the browser is idle, with the files known then", () => {
    const { idle, links } = stubBrowser(undefined);
    let files = { modules: [asset("wheel", "index.js")], styles: [] };
    preloadWhenIdle(() => files);
    expect(links).toHaveLength(0);
    files = { modules: [], styles: [] };
    idle.forEach((run) => run());
    expect(links).toHaveLength(0);
  });

  it("adds module preloads when idle", () => {
    const { idle, links } = stubBrowser({ effectiveType: "4g" });
    preloadWhenIdle(() => ({ modules: [asset("router", "index.js")], styles: [] }));
    idle.forEach((run) => run());
    expect(links.map((link) => [link.rel, link.href])).toEqual([
      ["modulepreload", asset("router", "index.js")],
    ]);
  });

  it("does nothing when the user saves data or the connection is slow", () => {
    for (const connection of [
      { saveData: true },
      { effectiveType: "2g" },
      { effectiveType: "slow-2g" },
    ]) {
      const { idle } = stubBrowser(connection);
      preloadWhenIdle(() => ({ modules: [asset("router", "index.js")], styles: [] }));
      expect(idle).toHaveLength(0);
    }
  });
});
