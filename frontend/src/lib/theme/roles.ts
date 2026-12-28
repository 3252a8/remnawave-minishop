/**
 * Variable roles of the theme contract: custom properties named by what they
 * mean, not by the screen that reads them.
 *
 * Each role is declared by the core with the value the Mini App has today
 * (`frontend/src/styles/base.css`, on `:root` and `.app-shell`, where the theme
 * tokens are), so declaring them changes nothing on screen. A theme sets a role
 * where it wants it to differ.
 *
 * The checkout window keeps its own variables (`--co-*`, documented in
 * docs/features/webapp-themes.md). Where one of them means a role, every rule of
 * the window that sets it sets the role on the same element and the old name
 * reads it (`--co-surface: var(--surface-raised)`): a theme may set either name.
 *
 * Roles already in use before the contract keep their meaning: `--font-ui`,
 * `--font-mono`, `--radius-card`, `--radius-control`.
 *
 * The core's own rules read a role as `var(--role-radius-card, var(--radius))`: what the
 * theme gives the role, else what the rule read before the roles. `--role-*` come with
 * the sheet of a theme of contract 2 (`ROLES_RULE`). A theme of the older format has
 * none: it may use a role's name for itself, and may change `--panel` or `--radius` on
 * one element (a window), as it always could.
 */

export const THEME_ROLE_GROUPS = [
  "surface",
  "radius",
  "font",
  "space",
  "motion",
  "tariff",
] as const;
export type ThemeRoleGroup = (typeof THEME_ROLE_GROUPS)[number];

export type ThemeRoleSpec = {
  readonly group: ThemeRoleGroup;
  readonly summary: string;
  /** The value the core declares; it is the one the Mini App has today. */
  readonly default: string;
  /** Older variables that read the role where they are set (the checkout window). */
  readonly synonyms?: readonly string[];
};

export const THEME_ROLES = {
  "--surface-raised": {
    group: "surface",
    summary: "Cards and panels that stand above the page.",
    default: "var(--panel)",
    synonyms: ["--co-surface"],
  },
  "--surface-sunken": {
    group: "surface",
    summary: "Wells: fields, segmented controls, requests and rows inside a surface.",
    default: "var(--panel-2)",
    synonyms: ["--co-sunken"],
  },
  "--surface-ground": {
    group: "surface",
    summary: "What lies under the cards: the page, or the panel of a window.",
    default: "var(--bg)",
    synonyms: ["--co-ground"],
  },
  "--radius-card": {
    group: "radius",
    summary: "Corners of cards and dialogs.",
    default: "var(--radius)",
  },
  "--radius-tile": {
    group: "radius",
    summary: "Corners of tiles and rows inside a card.",
    default: "var(--radius-control)",
    synonyms: ["--co-radius-tile"],
  },
  "--radius-control": {
    group: "radius",
    summary: "Corners of buttons and fields.",
    default: "var(--radius)",
  },
  "--radius-pill": {
    group: "radius",
    summary: "Fully rounded ends: chips, badges and pills.",
    default: "999px",
  },
  "--font-ui": {
    group: "font",
    summary: "Interface text. Composed with the country-flag face; themes set --font-sans.",
    default: "var(--font-country-flags), var(--font-sans)",
  },
  "--font-display": {
    group: "font",
    summary: "Headings (h1-h3). Unset: a heading takes the type around it.",
    default: "initial",
  },
  "--font-mono": {
    group: "font",
    summary: "Identifiers, codes and keys.",
    default:
      '"JetBrains Mono", "Fira Code", ui-monospace, "Cascadia Mono", "SF Mono", Menlo, Consolas, "Liberation Mono", monospace',
  },
  "--space-1": { group: "space", summary: "The smallest gap.", default: "4px" },
  "--space-2": { group: "space", summary: "Gap between related items.", default: "8px" },
  "--space-3": { group: "space", summary: "Gap inside a card.", default: "12px" },
  "--space-4": { group: "space", summary: "Padding of a card.", default: "16px" },
  "--space-5": { group: "space", summary: "Gap between blocks.", default: "20px" },
  "--space-6": { group: "space", summary: "Gap between sections.", default: "24px" },
  "--motion-base": {
    group: "motion",
    summary:
      "Ordinary transitions: hover, press, lists that open. The checkout window sets its own speed.",
    default: "160ms",
    synonyms: ["--co-speed"],
  },
  "--motion-slow": {
    group: "motion",
    summary: "Large movements: a screen that comes in, a part that unfolds.",
    default: "220ms",
  },
  "--tariff-accent": {
    group: "tariff",
    summary:
      "A tariff's own colour, set by the core on the element of that tariff. Unset elsewhere: each reader falls back to its own colour.",
    default: "initial",
  },
  "--tariff-contrast": {
    group: "tariff",
    summary: "Ink on the tariff's colour. Unset unless a theme sets it.",
    default: "initial",
  },
} as const satisfies Record<string, ThemeRoleSpec>;

export type ThemeRoleName = keyof typeof THEME_ROLES;
export const THEME_ROLE_NAMES = Object.keys(THEME_ROLES) as ThemeRoleName[];

/** The roles the core's rules read as `--role-*`; the rest are read by their own names. */
export const READ_ROLES = THEME_ROLE_NAMES.filter(
  (name) => THEME_ROLES[name].group !== "tariff" && name !== "--font-ui" && name !== "--font-mono"
);
/** `--radius-card` → `--role-radius-card`. */
export const roleReader = (name: string) => `--role-${name.slice(2)}`;
/** Stands before the sheet of a theme of contract 2; `css.py` writes the same. */
export const ROLES_RULE = `:root, .app-shell { ${READ_ROLES.map(
  (name) => `${roleReader(name)}: var(${name});`
).join(" ")} }`;
