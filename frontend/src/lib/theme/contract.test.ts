import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { buildThemeContract, serializeThemeContract, THEME_CONTRACT_PATH } from "./contract";
import {
  isThemePart,
  THEME_PART_NAME_PATTERN,
  THEME_PART_NAMES,
  THEME_PART_STATES,
  THEME_PARTS,
  THEME_PRIMITIVES,
  type ThemePartSpec,
} from "./parts";
import { THEME_BLOCK_ATTRIBUTES, THEME_CONTRACT_CLASSES } from "./blockAttributes";
import * as uiIcons from "../components/ui/icons";
import { THEME_LOOKS, THEME_SHELL_SETTINGS } from "./looks";
import { THEME_CASCADE_LAYERS } from "./layers";
import { THEME_ROLE_NAMES, THEME_ROLES, type ThemeRoleSpec } from "./roles";

const repoFile = (relative: string) =>
  readFileSync(new URL(`../../../../${relative}`, import.meta.url), "utf8");

// Every component of the app, as text, to find the parts it marks.
const components = import.meta.glob<string>("/src/**/*.svelte", {
  query: "?raw",
  import: "default",
  eager: true,
});

describe("theme contract", () => {
  it("theme-contract.json matches the part registry", () => {
    const stored = repoFile(THEME_CONTRACT_PATH);
    expect(
      stored.replaceAll("\r\n", "\n"),
      "Regenerate it: npm --prefix frontend run generate:theme-contract"
    ).toBe(serializeThemeContract());
  });

  it("names parts and states the documented way", () => {
    const contractStates: readonly string[] = THEME_PART_STATES;
    for (const name of THEME_PART_NAMES) {
      const spec: ThemePartSpec = THEME_PARTS[name];
      expect(name, name).toMatch(THEME_PART_NAME_PATTERN);
      expect(spec.summary.trim(), name).not.toBe("");
      for (const state of spec.ownStates ?? []) {
        expect(contractStates, `${name}: ${state} is a contract state`).not.toContain(state);
      }
      for (const synonym of spec.synonyms ?? []) {
        expect(synonym, name).toMatch(/^\.[a-z]/);
      }
      if (spec.group === "checkout") {
        expect(name.startsWith("checkout."), name).toBe(true);
        expect(spec.synonyms?.length, `${name} needs its documented class`).toBeTruthy();
      }
    }
  });

  it("styles only the primitives there are", () => {
    // A selector of a name no component carries styles nothing, silently.
    const sheets = import.meta.glob<string>("/src/styles/**/*.css", {
      query: "?raw",
      import: "default",
      eager: true,
    });
    const known: readonly string[] = THEME_PRIMITIVES;
    const unknown = Object.entries(sheets).flatMap(([file, css]) =>
      [...css.matchAll(/data-part-base="([^"]+)"/g)]
        .filter(([, name]) => !known.includes(name))
        .map(([, name]) => `${file}: ${name}`)
    );
    expect(Object.keys(sheets).length).toBeGreaterThan(5);
    expect(unknown).toEqual([]);
  });

  it("documents every part and state", () => {
    const page = repoFile("docs/features/theme-contract.md");
    const named = (name: string) => page.includes("`" + name + "`");
    expect(THEME_PART_NAMES.filter((name) => !named(name))).toEqual([]);
    expect(THEME_PART_STATES.filter((state) => !named(state))).toEqual([]);
    expect(THEME_CASCADE_LAYERS.filter((layer) => !named(layer))).toEqual([]);
    const roles = THEME_ROLE_NAMES.filter((name) => !name.startsWith("--space-"));
    expect(roles.filter((name) => !named(name))).toEqual([]);
    const synonyms = THEME_ROLE_NAMES.flatMap((name) => {
      const spec: ThemeRoleSpec = THEME_ROLES[name];
      return [...(spec.synonyms ?? [])];
    });
    expect(synonyms.filter((name) => !named(name))).toEqual([]);
    for (const spec of [...Object.values(THEME_LOOKS), ...Object.values(THEME_SHELL_SETTINGS)]) {
      expect(named(spec.attribute), spec.attribute).toBe(true);
      for (const value of Object.keys(spec.values))
        expect(page.includes(value), `${spec.attribute}: ${value}`).toBe(true);
    }
    expect(named("data-part-base")).toBe(true);
  });

  it("has every attribute and class the documentation names for themes", () => {
    const contract = buildThemeContract();
    const known = new Set([
      ...Object.values(contract.attributes),
      ...[...contract.looks, ...contract.shell_settings, ...contract.shell_states].map(
        (item) => item.attribute
      ),
      ...contract.block_attributes.map((item) => item.attribute),
    ]);
    // Said to be the core's own and to change with it.
    const inner = new Set(
      ".home-bottom .sub-status .device-card-head .home-sub-view .btn .card .is-active .is-locked".split(
        " "
      )
    );
    const classes = new Set([
      ...contract.classes.map((item) => `.${item.name}`),
      ...contract.parts.flatMap((part) => part.synonyms.map((name) => name.split("[")[0])),
      ...inner,
    ]);
    for (const page of ["theme-contract", "theme-authoring", "theme-effects", "theme-packages"]) {
      const text = repoFile(`docs/features/${page}.md`);
      const named = [...text.matchAll(/\bdata-[a-z][a-z0-9-]*(?![\w*-]|…)/g)].map(([name]) => name);
      expect(
        [...new Set(named)].filter((name) => !known.has(name)),
        page
      ).toEqual([]);
    }
    const page = repoFile("docs/features/theme-contract.md");
    const used = [...page.matchAll(/`(\.[a-z][\w-]+)(?:\[[^`]*)?`/g)].map(([, name]) => name);
    expect([...new Set(used)].filter((name) => !classes.has(name))).toEqual([]);
    for (const { attribute } of THEME_BLOCK_ATTRIBUTES)
      expect(page.includes(attribute), attribute).toBe(true);
    for (const { name } of THEME_CONTRACT_CLASSES) expect(page.includes(name), name).toBe(true);
  });

  it("names the icons a theme may use", () => {
    const names = Object.keys(uiIcons).filter((name) => /^[A-Z]/.test(name));
    expect(buildThemeContract().icons).toEqual(names.sort());
  });

  it("records the primitive of every block that is drawn with one", () => {
    const primitives: readonly string[] = THEME_PRIMITIVES;
    for (const name of primitives) expect(isThemePart(name), name).toBe(true);
    // `<Card … data-part="home.subscription">`: the block's base is "card".
    const tags: Record<string, string> = { Card: "card", Button: "button", Badge: "chip" };
    const wrong: string[] = [];
    for (const [file, text] of Object.entries(components)) {
      for (const match of text.matchAll(/<(Card|Button|Badge)\b[^>]*?\bdata-part="([^"{}]+)"/gs)) {
        const spec: ThemePartSpec | undefined = isThemePart(match[2])
          ? THEME_PARTS[match[2]]
          : undefined;
        if (match[2] !== tags[match[1]] && spec?.base !== tags[match[1]])
          wrong.push(`${file}: ${match[1]} ${match[2]}`);
      }
    }
    expect(wrong).toEqual([]);
    for (const name of THEME_PART_NAMES) {
      const spec: ThemePartSpec = THEME_PARTS[name];
      if (spec.base) expect(primitives, name).toContain(spec.base);
    }
  });

  it("marks elements only with registered parts", () => {
    expect(Object.keys(components).length).toBeGreaterThan(100);
    const unknown: string[] = [];
    for (const [file, text] of Object.entries(components)) {
      for (const match of text.matchAll(/\bdata-part="([^"{}]*)"/g)) {
        if (!isThemePart(match[1])) unknown.push(`${file}: ${match[1]}`);
      }
    }
    expect(unknown).toEqual([]);
  });
});
