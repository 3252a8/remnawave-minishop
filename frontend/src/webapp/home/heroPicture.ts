/**
 * The own picture of the hero and its frames as variables of its view; in the hero's
 * own chunk (`views/HomeHeroView.svelte`), with the catalogue of the built-in pictures.
 */
import type { CheckoutTone } from "$lib/appearance/art/pictures";
import { themePictureUrl } from "$lib/appearance/art/themeArtView";
import type { ThemeHero } from "$lib/theme/hero";

/**
 * The variables of an own picture and its frames: `--hero-own`, `--hero-frame-<state>`.
 * A built-in picture is drawn in the tone of the scheme (`themeArtView.ts`).
 */
export function heroPictureStyle(hero: ThemeHero, tone: CheckoutTone): string {
  const out: string[] = [];
  const url = (picture: string) => themePictureUrl(picture, tone);
  if (hero.picture && url(hero.picture)) out.push(`--hero-own:url("${url(hero.picture)}")`);
  for (const [state, picture] of Object.entries(hero.frames))
    if (picture && url(picture)) out.push(`--hero-frame-${state}:url("${url(picture)}")`);
  if (hero.pixelated) out.push("image-rendering:pixelated");
  return out.join(";");
}
