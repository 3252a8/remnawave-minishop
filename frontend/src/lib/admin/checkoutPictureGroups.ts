/** The built-in pictures in the order an owner sees them, by what they are of. */
import { GLASS_GROUPS } from "$lib/checkout/glass";
import { CHECKOUT_OBJECTS, CHECKOUT_PICTURES } from "$lib/checkout/layout";
import { builtinPicture } from "$lib/checkout/pictures";

export type CheckoutPictureGroup = keyof typeof GLASS_GROUPS | "objects" | "pictures";
type Name = Parameters<typeof builtinPicture>[0];
export type PictureGroup = { group: CheckoutPictureGroup; names: readonly Name[] };

/**
 * On a `stage` the glass figures come first: a flat picture is only a round window
 * there. The objects of screens are offered where a whole screen is dressed.
 */
export function pictureGroups(stage: boolean, objects: boolean): PictureGroup[] {
  const glass: PictureGroup[] = [
    { group: "plan", names: GLASS_GROUPS.plan },
    { group: "protection", names: GLASS_GROUPS.protection },
    { group: "network", names: GLASS_GROUPS.network },
    ...(objects ? [{ group: "objects" as const, names: CHECKOUT_OBJECTS }] : []),
  ];
  const flat: PictureGroup = { group: "pictures", names: CHECKOUT_PICTURES };
  return stage ? [...glass, flat] : [flat, ...glass];
}
