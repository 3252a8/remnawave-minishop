import { afterEach, describe, expect, it } from "vitest";

import type { UserExtensionPlugin } from "./extensionHost";
import { preloadStartupFiles, screenPluginFiles } from "./startupModulePreload";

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
    const stray = plugin("wheel", ["user.home.status"], { entry: "/elsewhere/index.js" });
    expect(screenPluginFiles([stray], "home")).toEqual({ modules: [], styles: [] });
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
