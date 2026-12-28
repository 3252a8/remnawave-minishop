/**
 * The theme editor's sections: what each one sets in `builder.json`, the
 * screen the preview shows for it, and the helpers the sections share. The draft
 * keeps only what differs from the built-in base, so "differs" is "sets anything"
 * and "Reset as in …" drops the section's parts.
 */
import { DEFAULT_THEME_PRESETS, type ThemeEntry, type ThemeVariant } from "./appearanceOptions";
import { setKey } from "$lib/builder/edits";
import { BUILDER_PILL_ROUND } from "$lib/theme/style";
import type { ThemeBuilder } from "$lib/theme/builder";
import { builderThemeEntry, onlyScheme } from "$lib/theme/builderCompile";
import type { BuilderPreviewScreen } from "$lib/webapp/builderPreview.svelte";

export type ThemeSection =
  | "about"
  | "colors"
  | "type"
  | "shape"
  | "surface"
  | "buttons"
  | "progress"
  | "icons"
  | "motion"
  | "backdrop"
  | "home"
  | "nav"
  | "devices"
  | "bonuses"
  | "support"
  | "settings"
  | "dialogs"
  | "css"
  | "compat";

/** The rail: the theme, its style everywhere, the cabinet's screens, code and checks. */
export const THEME_SECTION_GROUPS: { group: string; sections: ThemeSection[] }[] = [
  { group: "theme", sections: ["about"] },
  {
    group: "style",
    sections: [
      "colors",
      "type",
      "shape",
      "surface",
      "buttons",
      "progress",
      "icons",
      "motion",
      "backdrop",
    ],
  },
  {
    group: "screens",
    sections: ["home", "nav", "devices", "bonuses", "support", "settings", "dialogs"],
  },
  { group: "code", sections: ["css", "compat"] },
];

/** The parts of `builder.json` a section sets, besides its tokens (`themeSection.ts`). */
export const SECTION_KEYS: Record<ThemeSection, readonly string[]> = {
  about: [],
  colors: ["style.schemes", "style.scheme"],
  type: ["style.type"],
  shape: ["style.shape"],
  surface: ["style.material"],
  buttons: ["style.buttons"],
  progress: ["style.progress"],
  icons: ["style.icons"],
  motion: ["style.spacing", "style.motion", "style.haptics", "style.animate_values"],
  backdrop: ["style.background", "effects"],
  home: ["screens.cabinet.home", "screens.cabinet.plugins.home"],
  nav: ["screens.cabinet.nav"],
  devices: ["screens.cabinet.devices", "screens.cabinet.plugins.devices"],
  bonuses: ["screens.cabinet.bonuses", "screens.cabinet.plugins.invite"],
  support: ["screens.cabinet.support", "screens.cabinet.plugins.support"],
  settings: ["screens.cabinet.settings", "screens.cabinet.plugins.settings"],
  dialogs: ["screens.cabinet.dialogs"],
  css: [],
  compat: [],
};

/** Parts that "Take from a theme…" copies: the style by parameters, with the type. */
export const TAKEN_STYLE_KEYS = [
  "style.shape",
  "style.material",
  "style.buttons",
  "style.progress",
  "style.icons",
  "style.type",
] as const;

/**
 * The schemes of a theme: "both", or one ("light", "dark"), which the theme then opens in.
 * Back to both, the theme opens where its saved version did (a saved theme of both
 * schemes), else where its base does: one scheme for a while leaves no default behind.
 */
export function withSchemes(
  builder: ThemeBuilder,
  value: "both" | "light" | "dark",
  saved?: ThemeBuilder
): ThemeBuilder {
  if (value !== "both")
    return setKey(setKey(builder, "style.schemes", [value]), "style.scheme", value);
  const opened = saved && !onlyScheme(saved) ? saved.style?.scheme : undefined;
  return setKey(setKey(builder, "style.schemes", undefined), "style.scheme", opened);
}

/**
 * The value a setting is written with: none where the base already draws it, the value
 * otherwise — also the core's own look over a base that draws another (Win95, ASCII).
 */
export function againstBase<T>(value: T, base: T): T | undefined {
  return value === base ? undefined : value;
}

/** The numbers a base draws its form with, in pixels: where a slider stands without a value. */
export type BaseForm = {
  radius: number;
  pill: number;
  border: number;
  button: number;
  progress: number;
  stroke: number;
};
const CORE_FORM: BaseForm = {
  radius: 8,
  pill: BUILDER_PILL_ROUND,
  border: 1,
  button: 46,
  progress: 8,
  stroke: 2,
};
/** Windows 95 and ASCII draw a whole look of their own (`themes/<key>/style.css`). */
const WHOLE_FORMS: Readonly<Record<string, BaseForm>> = {
  win95: { radius: 0, pill: 0, border: 2, button: 34, progress: 14, stroke: 2 },
  ascii: { radius: 0, pill: 0, border: 1, button: 46, progress: 12, stroke: 1.75 },
};
/** `surface`: the look of the base (`looks.surface`). */
export function baseForm(surface = ""): BaseForm {
  return WHOLE_FORMS[surface] ?? CORE_FORM;
}

/** Whether a change drops the list of blocks a screen had for a computer alone. */
export function losesDesktop(before: ThemeBuilder, after: ThemeBuilder): boolean {
  const screens = (builder: ThemeBuilder) =>
    (builder.screens?.cabinet || {}) as Record<string, { desktop?: unknown } | undefined>;
  // The menu's «desktop» is its format on a computer: a choice, no list.
  return Object.entries(screens(before)).some(
    ([name, screen]) => name !== "nav" && screen?.desktop && !screens(after)[name]?.desktop
  );
}

/** The screen of the cabinet a section is seen on. */
export function previewScreen(section: ThemeSection): BuilderPreviewScreen {
  if (section === "devices") return "devices";
  if (section === "bonuses") return "invite";
  if (section === "support") return "support";
  if (section === "settings") return "settings";
  return "home";
}

/**
 * The purchase windows' own palettes («Paper», «Studio»: `checkout-surface.css`) as the
 * colours of a whole theme, the same values in each scheme.
 */
export const CHECKOUT_THEME_PALETTES: Record<
  ThemeVariant,
  { id: "paper" | "studio"; swatch: string; tokens: Record<string, string> }[]
> = {
  dark: [
    {
      id: "paper",
      swatch: "#eaf6ff",
      tokens: {
        accent: "#eaf6ff",
        bg: "#040606",
        panel: "#040606",
        panel_2: "#0b1013",
        panel_3: "#10171b",
        text: "#eaf6ff",
        muted: "#93a7b4",
        dim: "#7b8f9c",
        border: "#cfe8ff30",
        border_strong: "#cfe8ff80",
        accent_contrast: "#04080c",
      },
    },
    {
      id: "studio",
      swatch: "#8d7bff",
      tokens: {
        accent: "#f4f0ff",
        bg: "#07050d",
        panel: "#0d0a17",
        panel_2: "#13101e",
        panel_3: "#1a1627",
        text: "#f1ecff",
        muted: "#9f97ba",
        dim: "#8f87aa",
        border: "#ffffff1f",
        border_strong: "#ffffff33",
        accent_contrast: "#0c0917",
      },
    },
  ],
  light: [
    {
      id: "paper",
      swatch: "#15130f",
      tokens: {
        accent: "#15130f",
        bg: "#ece8de",
        panel: "#ece8de",
        panel_2: "#e4dfd3",
        panel_3: "#ddd7c9",
        text: "#15130f",
        muted: "#625d53",
        dim: "#6b665b",
        border: "#15130f38",
        border_strong: "#15130f",
        accent_contrast: "#ece8de",
      },
    },
    {
      id: "studio",
      swatch: "#12181d",
      tokens: {
        accent: "#12181d",
        bg: "#c3cfd6",
        panel: "#dbe3e7",
        panel_2: "#cfd9df",
        panel_3: "#c3cfd6",
        text: "#12181d",
        muted: "#333f48",
        dim: "#3a4750",
        border: "#12181d2b",
        border_strong: "#12181d40",
        accent_contrast: "#ffffff",
      },
    },
  ],
};

/**
 * Ready palettes of a scheme: the core's own, as the theme settings offer them, then the
 * purchase windows' «Paper» and «Studio».
 */
export function palettesOf(variant: ThemeVariant) {
  const core = DEFAULT_THEME_PRESETS[variant].map((preset) => ({
    id: preset.id,
    label: preset.label,
    swatch: preset.swatch,
    tokens: Object.fromEntries(
      Object.entries(preset.tokens).filter(
        ([name, value]) => value !== null && value !== undefined && name !== "radius"
      )
    ) as Record<string, string>,
  }));
  return [
    ...core,
    ...CHECKOUT_THEME_PALETTES[variant].map((palette) => ({ ...palette, label: palette.id })),
  ].map((palette) => ({
    ...palette,
    tokens: { ...withMenu(palette.tokens, variant), ...QUIET_SURFACES[variant] },
  }));
}

/**
 * The quiet surfaces as the core has them: a wash over whatever lies under. Windows 95 and
 * ASCII have greys of their own there, which stayed among the cards of a palette.
 */
export const QUIET_SURFACES: Record<ThemeVariant, Record<string, string>> = {
  dark: {
    surface_hover: "rgba(255,255,255,0.07)",
    surface_muted: "rgba(255,255,255,0.04)",
    surface_subtle: "rgba(255,255,255,0.03)",
    surface_subtle_border: "rgba(255,255,255,0.1)",
  },
  light: {
    surface_hover: "rgba(15,23,42,0.055)",
    surface_muted: "rgba(15,23,42,0.04)",
    surface_subtle: "rgba(15,23,42,0.025)",
    surface_subtle_border: "rgba(15,23,42,0.1)",
  },
};

/** The menu and the column of a computer: how dense the core draws them. */
export const MENU_GROUNDS: Record<string, Record<ThemeVariant, number>> = {
  nav_bg: { dark: 0.88, light: 0.94 },
  rail_bg: { dark: 0.55, light: 0.9 },
};

/**
 * The grounds of the menu in the colours of a palette, as the core has them for its own: by
 * night between the page and the cards, by day the cards', a little of the page through it.
 * Without them the menu stayed in the colour of the base.
 */
function withMenu(tokens: Record<string, string>, variant: ThemeVariant): Record<string, string> {
  const channels = (color: string) =>
    [1, 3, 5].map((at) => Number.parseInt(color.slice(at, at + 2), 16));
  const [page, card] = [channels(tokens.bg), channels(tokens.panel)];
  const share = variant === "dark" ? 0.3 : 1;
  const ground = page.map((value, at) => Math.round(value + (card[at] - value) * share)).join(", ");
  const grounds = Object.entries(MENU_GROUNDS).map(([name, alpha]) => [
    name,
    `rgba(${ground}, ${alpha[variant]})`,
  ]);
  return { ...tokens, ...Object.fromEntries(grounds) };
}

/**
 * Every colour of a scheme the core draws with, by groups. Three public tokens are not here:
 * no rule of the core reads `blue`, `surface_sheen` and `inset_highlight`, only a theme's own
 * CSS may.
 */
export const COLOR_GROUPS = {
  main: ["accent", "accent_contrast", "bg", "panel", "panel_2", "panel_3"],
  text: ["text", "muted", "dim"],
  lines: ["border", "border_strong"],
  surfaces: [
    "surface_hover",
    "surface_muted",
    "surface_subtle",
    "surface_subtle_border",
    "overlay_scrim",
    "nav_bg",
    "rail_bg",
    "surface_sheen_soft",
  ],
  success: ["success", "success_text", "success_soft", "success_border"],
  warning: ["warning", "warning_text", "warning_soft", "warning_border"],
  danger: ["danger", "danger_text", "danger_soft", "danger_border"],
  info: ["info", "info_text", "info_soft", "info_border"],
  admin: [
    "admin_bg",
    "admin_surface",
    "admin_surface_2",
    "admin_elev",
    "admin_border",
    "admin_border_strong",
    "admin_text",
    "admin_muted",
    "admin_dim",
    "admin_chart_stroke",
    "admin_chart_fill",
  ],
} as const;
/** What the admin takes from the cabinet's colours without a colour of its own. */
export const ADMIN_FALLBACKS: Readonly<Record<string, string>> = {
  admin_bg: "bg",
  admin_surface: "panel",
  admin_surface_2: "panel_2",
  admin_elev: "panel_3",
  admin_border: "border",
  admin_border_strong: "border_strong",
  admin_text: "text",
  admin_muted: "muted",
  admin_dim: "dim",
  admin_chart_stroke: "accent",
  admin_chart_fill: "accent",
};
export type ColorGroup = keyof typeof COLOR_GROUPS;
/** The colours of a scheme, every group in one list. */
export const COLOR_TOKENS = Object.values(COLOR_GROUPS).flat();

/**
 * The catalogue the preview draws: the shop's themes with the edited one compiled
 * from its base and its settings. The key of a built-in being edited is its own:
 * saving it makes a theme of the shop's own.
 */
export function previewCatalog(
  themes: ThemeEntry[],
  key: string,
  builder: ThemeBuilder
): { default_theme: string; themes: ThemeEntry[] } {
  const base = themes.find((theme) => theme.key === (builder.based_on || "dark"));
  const entry = builderThemeEntry(key, builder, base) as ThemeEntry;
  // The editor sends its sheets with the message (the draft's, not the saved ones).
  delete entry.css_file;
  delete entry.base_css_file;
  // «Open in …» of the library's menu is over the settings.
  const opens = themes.find((theme) => theme.key === key)?.active_variant;
  if (opens && entry.variants?.[opens]) entry.active_variant = opens;
  const others = themes.filter((theme) => theme.key !== key);
  return { default_theme: key, themes: [...others, entry] };
}

/** The home screen of the shop (or of the demo) on the admin's origin. */
function homeAddress(location: Location): URL {
  const url = new URL(location.href);
  const runtime = url.pathname.indexOf("/demo/runtime");
  if (runtime >= 0) {
    url.pathname = `${url.pathname.slice(0, runtime)}/demo/runtime/app/`;
  } else {
    const admin = url.pathname.lastIndexOf("/admin");
    url.pathname = `${admin >= 0 ? url.pathname.slice(0, admin) : ""}/home`;
  }
  url.search = "";
  url.hash = "";
  return url;
}

/** The address of the Mini App inside the editor: the same origin, the preview mode. */
export function builderPreviewUrl(location: Location): string {
  const url = homeAddress(location);
  url.searchParams.set("preview", "builder");
  return url.toString();
}

/** The home screen in a tab of its own, in a theme of the preview draft. */
export function themeHomeUrl(location: Location, themeKey: string): string {
  const url = homeAddress(location);
  url.searchParams.set("theme_preview", themeKey);
  return url.toString();
}
