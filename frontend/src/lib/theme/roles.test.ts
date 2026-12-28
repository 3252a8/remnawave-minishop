import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { READ_ROLES, roleReader, THEME_ROLE_NAMES, THEME_ROLES, type ThemeRoleSpec } from "./roles";

const read = (relative: string) =>
  readFileSync(new URL(`../../${relative}`, import.meta.url), "utf8").replaceAll("\r\n", "\n");
const flat = (text: string) => text.replace(/\s+/g, " ");

// Every style sheet of the checkout window, where the --co-* names live.
const checkout = ["checkout.css", "checkout-frame.css", "checkout-surface.css"].map((name) => ({
  name,
  text: read(`webapp/checkout/${name}`),
}));

// The cabinet's own styles: sheets and the <style> of its components, by name.
const SHEETS = Object.keys(
  import.meta.glob([
    "/src/styles/**/*.css",
    "/src/webapp/**/*.{css,svelte}",
    "/src/lib/components/patterns/webapp/**/*.svelte",
  ])
).filter((file) => !/checkout/i.test(file));

describe("variable roles", () => {
  it("are declared by the core with the value the registry names", () => {
    const base = flat(read("styles/base.css"));
    for (const name of THEME_ROLE_NAMES) {
      const spec: ThemeRoleSpec = THEME_ROLES[name];
      expect(base, name).toContain(`${name}: ${spec.default};`);
    }
  });

  it("are read by the cabinet itself, not by the checkout window alone", () => {
    // What a theme sets must show: a role with no reader is a promise the core does not
    // keep. The colour of a tariff belongs to the window.
    const cabinet = SHEETS.map((file) => read(file.replace("/src/", ""))).join("\n");
    for (const name of READ_ROLES)
      expect(cabinet, name).toMatch(
        new RegExp(`(?<!${roleReader(name)}: )var\\(${roleReader(name)},`)
      );
    for (const name of ["--font-ui", "--font-mono"]) expect(cabinet).toContain(`var(${name})`);
  });

  it("leave what a rule read before them where there is no theme of contract 2", () => {
    const cabinet = SHEETS.map((file) => read(file.replace("/src/", ""))).join("\n");
    // A read without the old value is empty for the core and for every older theme.
    expect(cabinet.match(/var\(--role-[\w-]+\)/g)).toBeNull();
    // The core sets the readers for its own settings alone, and never on :root.
    expect(read("styles/base.css")).not.toMatch(/--role-[\w-]+:/);
    // The checkout window has colours and corners of its own.
    const [window] = checkout;
    for (const name of READ_ROLES.filter((item) => item !== "--font-display"))
      expect(window.text, name).toContain(`${roleReader(name)}: initial;`);
  });

  it("are read through their old names in every rule of the window that sets them", () => {
    for (const name of THEME_ROLE_NAMES) {
      const spec: ThemeRoleSpec = THEME_ROLES[name];
      for (const synonym of spec.synonyms ?? []) {
        let rules = 0;
        for (const { name: file, text } of checkout) {
          for (const block of text.split("}")) {
            const own = block.match(new RegExp(`(^|[\\s;{])${synonym}:\\s*([^;]+);`));
            if (!own) continue;
            rules += 1;
            expect(own[2].trim(), `${file}: ${synonym}`).toBe(`var(${name})`);
            expect(block, `${file}: ${synonym} without ${name}`).toMatch(
              new RegExp(`(^|[\\s;{])${name}:`)
            );
          }
        }
        expect(rules, synonym).toBeGreaterThan(0);
      }
    }
  });
});
