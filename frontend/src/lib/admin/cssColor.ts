/**
 * Colours of a theme as the colour picker takes them (HEX with an optional alpha byte).
 * A theme writes any CSS colour, the core's own state colours are `color-mix()` of others.
 */
import { normalizeColorInput } from "$components/ui/colorInputValue";

/**
 * The accent of Windows 95 and ASCII: their looks set it in their own sheet, the themes have no
 * token for it, so a theme of theirs would show none (`themes/<key>/style.css`).
 */
export const LOOK_ACCENTS: Readonly<Record<string, Readonly<Record<"dark" | "light", string>>>> = {
  win95: { dark: "#19659f", light: "#000080" },
  ascii: { dark: "#ffffff", light: "#000000" },
};

/** `rgb(a)` and `color(srgb …)`, as a browser gives a computed colour, in HEX. */
export function computedColorHex(text: string): string | null {
  const match = text.trim().match(/^(rgba?|color)\(\s*(srgb\s+)?([^)]+)\)$/i);
  if (!match || (match[1].toLowerCase() === "color") !== Boolean(match[2])) return null;
  const scale = match[2] ? 255 : 1;
  const parts = match[3].split(/[\s,/]+/).filter(Boolean);
  if (parts.length < 3) return null;
  const channel = (part: string, unit: number) =>
    part.endsWith("%") ? (Number.parseFloat(part) / 100) * 255 : Number.parseFloat(part) * unit;
  const bytes = [
    ...parts.slice(0, 3).map((part) => channel(part, scale)),
    parts[3] === undefined ? 255 : channel(parts[3], 255),
  ].map((value) => Math.round(Math.min(255, Math.max(0, value))));
  if (bytes.some(Number.isNaN)) return null;
  return normalizeColorInput(
    `#${bytes.map((byte) => byte.toString(16).padStart(2, "0")).join("")}`
  );
}

/**
 * The colours of a scheme in HEX, by token: `color-mix()` and `var()` are worked out by the
 * browser with the scheme's own values. What is no colour is left out.
 */
export function schemeColorsHex(tokens: Record<string, string>): Record<string, string> {
  const probe = document.createElement("span");
  probe.hidden = true;
  for (const [name, value] of Object.entries(tokens))
    if (value) probe.style.setProperty(cssName(name), value);
  document.body.append(probe);
  try {
    return Object.fromEntries(
      Object.entries(tokens).flatMap(([name, value]) => {
        const plain = normalizeColorInput(value) ?? computedColorHex(value);
        if (plain) return [[name, plain]];
        probe.style.color = "";
        probe.style.color = value;
        // A value that is no colour is dropped by the browser: nothing to show then.
        const hex = probe.style.color ? computedColorHex(getComputedStyle(probe).color) : null;
        return hex ? [[name, hex]] : [];
      })
    );
  } finally {
    probe.remove();
  }
}
const cssName = (token: string) =>
  token.startsWith("--") ? token : `--${token.replaceAll("_", "-")}`;
