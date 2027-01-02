/** The people's colours in the order of their invitations; the owner has the shop's accent. */
const PEOPLE = ["#4a93e0", "#e08b35", "#c565a8", "#8a73e6", "#2fa5a5", "#b59a2c"];
/** Closer hues than this are hard to tell apart in the bar. */
const NEAR_DEGREES = 32;

function hue(color: string): number | null {
  const hex = /^#([0-9a-f]{6})$/i.exec(color.trim())?.[1];
  if (!hex) return null;
  const [r, g, b] = [0, 2, 4].map((at) => parseInt(hex.slice(at, at + 2), 16) / 255) as [
    number,
    number,
    number,
  ];
  const high = Math.max(r, g, b);
  const spread = high - Math.min(r, g, b);
  // A grey accent is near none of them.
  if (spread < 0.08) return null;
  const sixth =
    high === r ? ((g - b) / spread) % 6 : high === g ? (b - r) / spread + 2 : (r - g) / spread + 4;
  return (sixth * 60 + 360) % 360;
}

/** The colours without those that look like the accent of this shop. */
export function peopleColors(accent: string): string[] {
  const own = hue(accent);
  if (own === null) return PEOPLE;
  return PEOPLE.filter((color) => {
    const distance = Math.abs((hue(color) ?? 0) - own);
    return Math.min(distance, 360 - distance) >= NEAR_DEGREES;
  });
}

function shopAccent(): string {
  if (typeof document === "undefined") return "";
  const shell = document.querySelector(".app-shell") ?? document.documentElement;
  return getComputedStyle(shell).getPropertyValue("--accent");
}

/** Index 0 is the owner; the people follow in the order of their invitations. */
export function familyColor(index: number): string {
  if (index === 0) return "var(--accent)";
  const colors = peopleColors(shopAccent());
  return colors[(index - 1) % colors.length] ?? "var(--accent)";
}
