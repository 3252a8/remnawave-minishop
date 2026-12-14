/**
 * Abstract illustrations for the demo tariffs (docs demo, mock API and the
 * admin preview). Plain SVG, transparent background, so a card can let the
 * picture rise above its top edge.
 */

function svgUri(body: string): string {
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="50 -8 220 236">${body}</svg>`;
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}

const sparkle = (x: number, y: number, r: number, color: string, opacity = 1) =>
  `<path d="M${x} ${y - r}C${x + r * 0.18} ${y - r * 0.18} ${x + r * 0.18} ${y - r * 0.18} ${x + r} ${y}C${x + r * 0.18} ${y + r * 0.18} ${x + r * 0.18} ${y + r * 0.18} ${x} ${y + r}C${x - r * 0.18} ${y + r * 0.18} ${x - r * 0.18} ${y + r * 0.18} ${x - r} ${y}C${x - r * 0.18} ${y - r * 0.18} ${x - r * 0.18} ${y - r * 0.18} ${x} ${y - r}Z" fill="${color}" opacity="${opacity}"/>`;

/** A landscape fades out towards the edges: cut straight, it would show the picture's box. */
const SOFT_EDGES = `
  <radialGradient id="f" cx="50%" cy="48%" r="53%"><stop offset=".62" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
  <mask id="v" maskUnits="userSpaceOnUse" x="50" y="-8" width="220" height="236"><rect x="50" y="-8" width="220" height="236" fill="url(#f)"/></mask>`;

/** A warm rising sun over soft dunes: "try it". */
const TRIAL = svgUri(`
<defs>${SOFT_EDGES}
  <radialGradient id="s" cx="50%" cy="45%" r="55%"><stop offset="0" stop-color="#ffe7a8"/><stop offset=".55" stop-color="#f5a524"/><stop offset="1" stop-color="#d9631e"/></radialGradient>
  <radialGradient id="g" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="#f5a524" stop-opacity=".45"/><stop offset="1" stop-color="#f5a524" stop-opacity="0"/></radialGradient>
  <linearGradient id="d1" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7a3d16"/><stop offset="1" stop-color="#3a1d0c"/></linearGradient>
  <linearGradient id="d2" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#b8611f"/><stop offset="1" stop-color="#5c2d10"/></linearGradient>
</defs>
<g mask="url(#v)">
<circle cx="160" cy="104" r="104" fill="url(#g)"/>
<circle cx="160" cy="108" r="62" fill="url(#s)"/>
<g fill="none" stroke="#ffd27a" stroke-width="3" stroke-linecap="round" opacity=".75">
  <path d="M160 18v16M160 182v4M70 108h-16M266 108h-16M96 44l11 11M224 44l-11 11"/>
</g>
<path d="M0 170C60 140 110 150 160 165S260 150 320 140V220H0Z" fill="url(#d2)"/>
<path d="M0 190C70 170 120 178 180 192S280 182 320 175V220H0Z" fill="url(#d1)"/>
</g>
${sparkle(250, 48, 9, "#ffe7a8", 0.9)}${sparkle(62, 70, 6, "#ffe7a8", 0.7)}`);

/** Calm night waves under a crescent: "basic and steady". */
const BASE = svgUri(`
<defs>${SOFT_EDGES}
  <linearGradient id="m" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#e6f3ff"/><stop offset="1" stop-color="#8cc8ff"/></linearGradient>
  <radialGradient id="h" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="#5ab0ff" stop-opacity=".4"/><stop offset="1" stop-color="#5ab0ff" stop-opacity="0"/></radialGradient>
  <linearGradient id="w1" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2f7fd6"/><stop offset="1" stop-color="#173f73"/></linearGradient>
  <linearGradient id="w2" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1d5aa3"/><stop offset="1" stop-color="#0d2547"/></linearGradient>
</defs>
<g mask="url(#v)">
<circle cx="190" cy="78" r="96" fill="url(#h)"/>
<path d="M214 30a56 56 0 1 0 38 92a46 46 0 1 1 -38 -92Z" fill="url(#m)"/>
<path d="M0 150C40 132 80 132 120 150S200 168 240 150S300 132 320 140V220H0Z" fill="url(#w1)"/>
<path d="M0 178C46 162 86 164 130 178S214 194 258 178S306 166 320 170V220H0Z" fill="url(#w2)"/>
<path d="M18 150c22-8 40-8 62 0M150 160c22-8 40-8 62 0" stroke="#9fd2ff" stroke-width="3" stroke-linecap="round" fill="none" opacity=".55"/>
</g>
${sparkle(84, 52, 7, "#e6f3ff", 0.9)}${sparkle(116, 92, 4, "#e6f3ff", 0.7)}${sparkle(276, 58, 5, "#e6f3ff", 0.8)}`);

/** A faceted crystal on a pedestal: "the balanced choice". */
const STANDARD = svgUri(`
<defs>
  <radialGradient id="h" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="#19e68c" stop-opacity=".45"/><stop offset="1" stop-color="#19e68c" stop-opacity="0"/></radialGradient>
  <linearGradient id="a" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#b9ffdf"/><stop offset="1" stop-color="#19e68c"/></linearGradient>
  <linearGradient id="b" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#19e68c"/><stop offset="1" stop-color="#0a7d4b"/></linearGradient>
  <linearGradient id="c" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0f9c5e"/><stop offset="1" stop-color="#05432a"/></linearGradient>
</defs>
<circle cx="160" cy="100" r="108" fill="url(#h)"/>
<ellipse cx="160" cy="196" rx="86" ry="14" fill="#0a7d4b" opacity=".35"/>
<path d="M160 14L214 70L160 188L106 70Z" fill="url(#b)"/>
<path d="M160 14L214 70H160Z" fill="url(#a)"/>
<path d="M160 14L106 70H160Z" fill="#7dffc4"/>
<path d="M106 70L160 188L148 70Z" fill="url(#c)"/>
<path d="M214 70L160 188L172 70Z" fill="#0c6e43"/>
<path d="M148 70H172L160 188Z" fill="#14c97b"/>
<path d="M126 52L160 22" stroke="#eafff5" stroke-width="3" stroke-linecap="round" opacity=".8"/>
${sparkle(232, 40, 9, "#d6ffee", 0.9)}${sparkle(84, 112, 6, "#d6ffee", 0.75)}${sparkle(246, 138, 4, "#d6ffee", 0.6)}`);

/** A ringed planet among stars: "everything, everywhere". */
const PREMIUM = svgUri(`
<defs>
  <radialGradient id="h" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="#b18cff" stop-opacity=".5"/><stop offset="1" stop-color="#b18cff" stop-opacity="0"/></radialGradient>
  <linearGradient id="p" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#efe4ff"/><stop offset=".45" stop-color="#b18cff"/><stop offset="1" stop-color="#5b2fb8"/></linearGradient>
  <linearGradient id="r" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#ffd6f4" stop-opacity=".2"/><stop offset=".5" stop-color="#ffd6f4"/><stop offset="1" stop-color="#ffd6f4" stop-opacity=".2"/></linearGradient>
  <clipPath id="top"><rect x="0" y="0" width="320" height="112"/></clipPath>
</defs>
<circle cx="160" cy="112" r="108" fill="url(#h)"/>
<ellipse cx="160" cy="116" rx="122" ry="26" fill="none" stroke="url(#r)" stroke-width="9" opacity=".9"/>
<circle cx="160" cy="112" r="64" fill="url(#p)"/>
<path d="M112 92c24-10 70-10 96 2M104 122c30 10 84 10 112-2" stroke="#efe4ff" stroke-width="5" stroke-linecap="round" fill="none" opacity=".35"/>
<ellipse cx="160" cy="116" rx="122" ry="26" fill="none" stroke="url(#r)" stroke-width="9" clip-path="url(#top)" opacity="0"/>
<path d="M38 116a122 26 0 0 0 244 0" fill="none" stroke="url(#r)" stroke-width="9"/>
${sparkle(54, 40, 8, "#f3ebff", 0.95)}${sparkle(268, 52, 6, "#f3ebff", 0.85)}${sparkle(250, 186, 5, "#f3ebff", 0.7)}${sparkle(76, 178, 4, "#f3ebff", 0.6)}`);

export const DEMO_TARIFF_ART: Record<string, string> = {
  trial: TRIAL,
  base: BASE,
  standard: STANDARD,
  premium: PREMIUM,
};
