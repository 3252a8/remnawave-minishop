export type TokenMap = Record<string, unknown>;
export type ThemeVariant = "dark" | "light";
export type ThemeEntry = Record<string, unknown> & {
  active_variant?: string | null;
  css_file?: string;
  css_variables?: Record<string, string> | null;
  css_variables_by_variant?: Record<string, Record<string, string>> | null;
  default?: boolean;
  hidden?: boolean;
  key: string;
  tokens?: TokenMap | null;
  use_in_admin?: boolean;
  variant_alias_for?: string | null;
  variants?: Record<string, TokenMap | null> | null;
};
export type ThemeCatalog = { default_theme: string; themes: ThemeEntry[] };
export type ThemePreset = { id: string; label: string; swatch: string; tokens: TokenMap };

export const DEFAULT_THEME_KEY = "dark";
export const DEFAULT_THEME_VARIANTS: ThemeVariant[] = ["dark", "light"];

const SANS_FALLBACK = '-apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif';
const MONO_FALLBACK = 'ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace';

const quoteFontFamily = (family: string): string =>
  /^[A-Za-z0-9_-]+$/.test(String(family || "")) ? family : `"${family}"`;

export const googleSansFontStack = (family: string): string =>
  `${quoteFontFamily(family)}, ${SANS_FALLBACK}`;

export const googleMonoFontStack = (family: string): string =>
  `${quoteFontFamily(family)}, ${MONO_FALLBACK}`;

export const DEFAULT_THEME_PRESETS: Record<ThemeVariant, ThemePreset[]> = {
  dark: [
    {
      id: "emerald",
      label: "Emerald",
      swatch: "#00fe7a",
      tokens: {
        color_scheme: "dark",
        bg: "#03070b",
        panel: "#111820",
        panel_2: "#0b1118",
        panel_3: "#17212b",
        text: "#f2f7f4",
        muted: "#a9b4b0",
        dim: "#7a8480",
        border: "rgba(255, 255, 255, 0.12)",
        border_strong: "rgba(255, 255, 255, 0.2)",
        accent: null,
        radius: "8px",
      },
    },
    {
      id: "ocean",
      label: "Ocean",
      swatch: "#38bdf8",
      tokens: {
        color_scheme: "dark",
        accent: "#38bdf8",
        bg: "#06111f",
        panel: "#0d1b2e",
        panel_2: "#071426",
        panel_3: "#13263d",
        text: "#eff8ff",
        muted: "#a5b8ca",
        dim: "#748698",
        border: "rgba(148, 197, 255, 0.16)",
        border_strong: "rgba(148, 197, 255, 0.28)",
      },
    },
    {
      id: "rose",
      label: "Rose",
      swatch: "#fb7185",
      tokens: {
        color_scheme: "dark",
        accent: "#fb7185",
        bg: "#12070d",
        panel: "#211019",
        panel_2: "#170912",
        panel_3: "#2b1721",
        text: "#fff4f6",
        muted: "#d7aab4",
        dim: "#9a7780",
        border: "rgba(251, 113, 133, 0.18)",
        border_strong: "rgba(251, 113, 133, 0.34)",
      },
    },
    {
      id: "neutral",
      label: "Neutral",
      swatch: "#e5e7eb",
      tokens: {
        color_scheme: "dark",
        accent: "#e5e7eb",
        bg: "#050505",
        panel: "#161616",
        panel_2: "#0d0d0d",
        panel_3: "#222222",
        text: "#f5f5f5",
        muted: "#b5b5b5",
        dim: "#818181",
        border: "rgba(255, 255, 255, 0.12)",
        border_strong: "rgba(255, 255, 255, 0.24)",
      },
    },
  ],
  light: [
    {
      id: "clean",
      label: "Clean",
      swatch: "#047857",
      tokens: {
        color_scheme: "light",
        accent: null,
        bg: "#f7f8fb",
        panel: "#ffffff",
        panel_2: "#f1f5f9",
        panel_3: "#e8edf3",
        text: "#0b1220",
        muted: "#3f4b5f",
        dim: "#526174",
        border: "rgba(15, 23, 42, 0.14)",
        border_strong: "rgba(15, 23, 42, 0.26)",
        radius: "8px",
      },
    },
    {
      id: "mint",
      label: "Mint",
      swatch: "#059669",
      tokens: {
        color_scheme: "light",
        accent: "#047857",
        bg: "#f2fbf7",
        panel: "#ffffff",
        panel_2: "#eaf7f1",
        panel_3: "#dcefe7",
        text: "#10231b",
        muted: "#4a6358",
        dim: "#677971",
        border: "rgba(16, 35, 27, 0.12)",
        border_strong: "rgba(16, 35, 27, 0.22)",
      },
    },
    {
      id: "sky",
      label: "Sky",
      swatch: "#2563eb",
      tokens: {
        color_scheme: "light",
        accent: "#2563eb",
        bg: "#f6f9ff",
        panel: "#ffffff",
        panel_2: "#edf4ff",
        panel_3: "#dfeafd",
        text: "#101828",
        muted: "#475467",
        dim: "#667085",
        border: "rgba(37, 99, 235, 0.14)",
        border_strong: "rgba(37, 99, 235, 0.25)",
      },
    },
    {
      id: "warm",
      label: "Warm",
      swatch: "#d97706",
      tokens: {
        color_scheme: "light",
        accent: "#9a3412",
        bg: "#fbfaf7",
        panel: "#ffffff",
        panel_2: "#f7f1e8",
        panel_3: "#efe5d5",
        text: "#1f1a14",
        muted: "#685f53",
        dim: "#7d7366",
        border: "rgba(31, 26, 20, 0.12)",
        border_strong: "rgba(31, 26, 20, 0.22)",
      },
    },
  ],
};

/** What a package says of itself: in the owner's language, else in any it has. */
export function packageDescription(
  said: Record<string, string> | null | undefined,
  lang: string
): string {
  return said?.[lang] || said?.en || said?.ru || Object.values(said || {}).find(Boolean) || "";
}
