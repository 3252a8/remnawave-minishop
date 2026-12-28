/**
 * Builds `backend/config/theme_packages/contract/theme-contract.json` from the registries of the contract: parts
 * (`parts.ts`), cascade layers (`layers.ts`), variable roles (`roles.ts`), looks
 * (`looks.ts`) and what stands on the cells and cards (`blockAttributes.ts`).
 *
 * The file is generated (`npm --prefix frontend run generate:theme-contract`)
 * and guarded by `contract.test.ts`: a registry change without a regenerated
 * file fails the tests.
 */
import icons from "../components/ui/icons.ts?raw";
import { THEME_BLOCK_ATTRIBUTES, THEME_CONTRACT_CLASSES } from "./blockAttributes";
import { effectParts } from "./effectTargets";
import { THEME_SHELL_STATE_NAMES, THEME_SHELL_STATES, type ShellStateSpec } from "./shellStates";
import {
  THEME_INHERITED_LOOKS,
  THEME_INHERITED_LOOKS_LAYER,
  THEME_LOOK_NAMES,
  THEME_LOOK_STYLE_SHEETS,
  THEME_LOOKS,
  THEME_SHELL_SETTING_NAMES,
  THEME_SHELL_SETTINGS,
  type ThemeSettingSpec,
} from "./looks";
import {
  THEME_PART_GROUPS,
  THEME_PRIMITIVES,
  THEME_PART_NAMES,
  THEME_PART_STATES,
  THEME_PARTS,
  type ThemePartSpec,
} from "./parts";
import { THEME_CASCADE_LAYER_SUMMARIES, THEME_CASCADE_LAYERS } from "./layers";
import {
  ROLES_RULE,
  THEME_ROLE_GROUPS,
  THEME_ROLE_NAMES,
  THEME_ROLES,
  type ThemeRoleSpec,
} from "./roles";

export const THEME_CONTRACT_PATH = "backend/config/theme_packages/contract/theme-contract.json";

export type ThemeContractPart = {
  name: string;
  group: string;
  summary: string;
  states: string[];
  own_states: string[];
  synonyms: string[];
  base: string | null;
};

export type ThemeContractSetting = {
  name: string;
  attribute: string;
  summary: string;
  default: string;
  values: { name: string; summary: string }[];
};

export type ThemeContractLayer = { name: string; summary: string };

export type ThemeContractVariable = {
  name: string;
  group: string;
  summary: string;
  default: string;
  synonyms: string[];
};

export type ThemeContract = {
  $comment: string;
  theme_api: number;
  attributes: { part: string; state: string; part_base: string };
  states: string[];
  groups: string[];
  primitives: string[];
  rules: { add: string; rename: string; remove: string };
  parts: ThemeContractPart[];
  /** The parts a theme's JavaScript may lay a layer over (effectTargets.ts). */
  effect_parts: string[];
  layers: ThemeContractLayer[];
  variable_groups: string[];
  variables: ThemeContractVariable[];
  /** Stands before the sheet of a theme of contract 2 (roles.ts). */
  roles_rule: string;
  looks: ThemeContractSetting[];
  shell_settings: ThemeContractSetting[];
  /** What the core says about the customer and the screen (lib/theme/shellStates.ts). */
  shell_states: ThemeContractState[];
  /** Attributes below the shell: of the cells, the cards, the falling shapes. */
  block_attributes: ThemeContractBlockAttribute[];
  /** Classes kept besides the synonyms of parts. */
  classes: { name: string; summary: string }[];
  /** The icons a theme may name (`icon` of a status of the places). */
  icons: string[];
  look_style_sheets: string[];
  inherited_looks: { layer: string; values: string[] };
};

export type ThemeContractBlockAttribute = {
  attribute: string;
  summary: string;
  on: string[];
  values: string[];
};

export type ThemeContractState = {
  name: string;
  attribute: string;
  summary: string;
  values: { name: string; summary: string }[];
};

function setting(name: string, spec: ThemeSettingSpec): ThemeContractSetting {
  return {
    name,
    attribute: spec.attribute,
    summary: spec.summary,
    default: spec.default,
    values: Object.entries(spec.values).map(([value, summary]) => ({ name: value, summary })),
  };
}

/** The names `components/ui/icons.ts` exports: read from its text, the set itself is large. */
function exportedIcons(source: string): string[] {
  const list = source.match(/export \{([^}]*)\} from "@lucide\/svelte"/)?.[1] ?? "";
  const own = [...source.matchAll(/export \{ default as (\w+) \}/g)].map((match) => match[1]);
  const names = list.split(",").map(
    (item) =>
      item
        .trim()
        .split(/\s+as\s+/)
        .at(-1) || ""
  );
  return [...names, ...own].filter((name) => /^[A-Z]/.test(name)).sort();
}

export function buildThemeContract(): ThemeContract {
  return {
    $comment:
      "Generated from frontend/src/lib/theme/{parts,layers,roles,looks,shellStates,blockAttributes}.ts by `npm --prefix frontend run generate:theme-contract`. Do not edit.",
    theme_api: 2,
    attributes: { part: "data-part", state: "data-state", part_base: "data-part-base" },
    states: [...THEME_PART_STATES],
    groups: [...THEME_PART_GROUPS],
    primitives: [...THEME_PRIMITIVES],
    rules: {
      add: "free",
      rename:
        "the old name stays a synonym for at least two minor releases; CHANGELOG.md, For theme authors",
      remove: "only with a new theme_api",
    },
    parts: THEME_PART_NAMES.map((name) => {
      const spec: ThemePartSpec = THEME_PARTS[name];
      return {
        name,
        group: spec.group,
        summary: spec.summary,
        states: [...(spec.states ?? [])],
        own_states: [...(spec.ownStates ?? [])],
        synonyms: [...(spec.synonyms ?? [])],
        base: spec.base ?? null,
      };
    }),
    effect_parts: effectParts(),
    layers: THEME_CASCADE_LAYERS.map((name) => ({
      name,
      summary: THEME_CASCADE_LAYER_SUMMARIES[name],
    })),
    variable_groups: [...THEME_ROLE_GROUPS],
    variables: THEME_ROLE_NAMES.map((name) => {
      const spec: ThemeRoleSpec = THEME_ROLES[name];
      return {
        name,
        group: spec.group,
        summary: spec.summary,
        default: spec.default,
        synonyms: [...(spec.synonyms ?? [])],
      };
    }),
    roles_rule: ROLES_RULE,
    looks: THEME_LOOK_NAMES.map((name) => setting(name, THEME_LOOKS[name])),
    shell_settings: THEME_SHELL_SETTING_NAMES.map((name) =>
      setting(name, THEME_SHELL_SETTINGS[name])
    ),
    shell_states: THEME_SHELL_STATE_NAMES.map((name) => {
      const spec: ShellStateSpec = THEME_SHELL_STATES[name];
      return {
        name,
        attribute: spec.attribute,
        summary: spec.summary,
        values: Object.entries(spec.values).map(([value, summary]) => ({ name: value, summary })),
      };
    }),
    block_attributes: THEME_BLOCK_ATTRIBUTES.map(({ attribute, summary, on, values }) => ({
      attribute,
      summary,
      on: [...on],
      values: [...values],
    })),
    classes: THEME_CONTRACT_CLASSES.map((item) => ({ ...item })),
    icons: exportedIcons(icons),
    look_style_sheets: [...THEME_LOOK_STYLE_SHEETS],
    inherited_looks: { layer: THEME_INHERITED_LOOKS_LAYER, values: [...THEME_INHERITED_LOOKS] },
  };
}

export function serializeThemeContract(contract: ThemeContract = buildThemeContract()): string {
  return JSON.stringify(contract, null, 2) + "\n";
}
