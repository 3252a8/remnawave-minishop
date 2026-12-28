/**
 * How a tariff looks, kept with the tariff (`tariffs.json`, `appearance`): its colour,
 * picture, glass figure, label and corner. A template's own looks (`tariffs` of the
 * template) win over it field by field, and its picture over both the tariff's picture
 * and figure: a template that chose a picture draws that one everywhere.
 */
import type { CheckoutTariffAppearance, LocalizedText } from "./layout";

export type TariffAppearance = {
  accent?: string;
  /** `builtin:<name>` of the set or an uploaded picture. */
  picture?: string;
  /** The name of a glass figure, for windows that put the tariff on a stage. */
  figure?: string;
  label?: LocalizedText;
  corner?: string;
};

/** A tariff's look in a template; `figure` is `builtin:<name>` as pictures are. */
export type MergedTariffLook = CheckoutTariffAppearance & { figure?: string };

export function mergedTariffLook(
  own: TariffAppearance | null | undefined,
  template: CheckoutTariffAppearance | null | undefined
): MergedTariffLook {
  const look: MergedTariffLook = {};
  if (template?.image) look.image = template.image;
  else {
    if (own?.picture) look.image = own.picture;
    if (own?.figure) look.figure = `builtin:${own.figure}`;
  }
  const accent = template?.accent || own?.accent;
  if (accent) look.accent = accent;
  const label = template?.label ?? own?.label;
  if (label) look.label = label;
  const corner = template?.corner || own?.corner;
  if (corner) look.corner = corner;
  return look;
}

/** The shop's tariffs' own looks, by key, for the screens that draw a tariff outside a window. */
let shopLooks = $state.raw<Readonly<Record<string, TariffAppearance>>>({});

export function setShopTariffLooks(looks: Readonly<Record<string, TariffAppearance>>): void {
  shopLooks = looks;
}

export function shopTariffLook(key: string): TariffAppearance | null {
  return shopLooks[key] || null;
}
