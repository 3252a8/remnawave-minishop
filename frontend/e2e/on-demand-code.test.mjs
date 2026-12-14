import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

// One direct import is enough to bring the templated windows, or the template
// editor, back into everybody's first load, and nothing else would notice.

const SRC = fileURLToPath(new URL("../src/", import.meta.url));
const IMPORT = /^\s*(?:import|export)\s+(?!type\b)(?:[^"';]*?\sfrom\s+)?["']([^"']+)["']/gm;

function resolveImport(from, target) {
  const base = target.startsWith("$lib/")
    ? path.join(SRC, "lib", target.slice(5))
    : target.startsWith("$components/")
      ? path.join(SRC, "lib/components", target.slice(12))
      : target.startsWith(".")
        ? path.resolve(path.dirname(from), target)
        : "";
  if (!base) return null;
  const bare = base.replace(/\.js$/, "");
  return (
    [base, bare, `${bare}.ts`, `${bare}/index.ts`].find(
      (file) => /\.\w+$/.test(file) && existsSync(file)
    ) || null
  );
}

/** Files that come with `entry`, dynamic imports and types left out. */
function loadedWith(entry) {
  const seen = new Set();
  const queue = [path.join(SRC, entry)];
  while (queue.length) {
    const file = queue.pop();
    const name = path.relative(SRC, file).split(path.sep).join("/");
    if (seen.has(name)) continue;
    seen.add(name);
    if (!/\.(ts|svelte)$/.test(file)) continue;
    for (const [, target] of readFileSync(file, "utf8").matchAll(IMPORT)) {
      const next = resolveImport(file, target);
      if (next) queue.push(next);
    }
  }
  return seen;
}

const matching = (files, pattern) => [...files].filter((file) => pattern.test(file));

describe("code loaded on demand", () => {
  it("keeps checkout templates out of the app's start", () => {
    const start = loadedWith("main.ts");
    expect(start).toContain("webapp/payment-dialogs/PaymentCheckoutDialog.svelte");
    expect(start).toContain("webapp/payment-dialogs/BalanceTopupDialog.svelte");
    expect(
      matching(
        start,
        /^webapp\/checkout\/(blocks\/|checkout[\w-]*\.css|\w+Window)|^lib\/checkout\/(resolve|pictures|endDate|layout|builtins)\b/
      )
    ).toEqual([]);
  });

  it("keeps the template editor and its preview out of the Appearance section", () => {
    const section = loadedWith("admin/sections/AppearanceSection.svelte");
    expect(section).toContain("admin/sections/appearance/checkout/CheckoutLayoutsPanel.svelte");
    expect(
      matching(
        section,
        /CheckoutLayoutEditor\.svelte|CheckoutPreviewPane|CheckoutEditor\.css|^webapp\/checkout\//
      )
    ).toEqual([]);
  });
});
