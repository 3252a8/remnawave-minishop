import { READ_ROLES, roleReader } from "../theme/roles";

/**
 * Lists, tips and explanations open over a purchase window, not in it, so the colours,
 * corners and print of its template do not reach them. They take them from the window they
 * were opened in; outside such a window there is nothing to take and the theme is left.
 */
const TAKEN = [
  "--bg",
  "--panel",
  "--panel-2",
  "--panel-3",
  "--text",
  "--muted",
  "--dim",
  "--surface-muted",
  "--border",
  "--border-strong",
  "--control-border",
  "--accent",
  "--accent-contrast",
  "--radius",
  "--radius-card",
  "--radius-control",
  "--radius-inner",
  "--co-selected",
] as const;
/** A window has its own colours and corners: over it the core's rules read those. */
const ROLES = READ_ROLES.map((name) => `${roleReader(name)}: initial`);

export type FloatingLook = { style?: string; "data-checkout-look"?: "" };

export function floatingLook(opener: Element | null | undefined): FloatingLook {
  const window = opener?.closest(".checkout");
  if (!window) return {};
  const look = getComputedStyle(window);
  const taken = TAKEN.flatMap((name) => {
    const value = look.getPropertyValue(name).trim();
    return value ? [`${name}: ${value}`] : [];
  });
  return {
    style: [...taken, ...ROLES, `font-family: ${look.fontFamily}`].join("; "),
    "data-checkout-look": "",
  };
}
