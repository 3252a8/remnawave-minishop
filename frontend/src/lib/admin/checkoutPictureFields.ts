/** The fields of a template that hold an uploaded picture. */
import type { CheckoutLayout } from "$lib/checkout/layout";

/** Every uploaded picture a template names. */
export function uploadedPictures(layout: CheckoutLayout): Set<string> {
  const named = [
    layout.picture,
    ...Object.values(layout.tariffs).map((look) => look.image),
    ...Object.values(layout.scenarios).map((screen) => screen?.picture),
  ];
  return new Set(
    named.filter((url): url is string => Boolean(url) && !url!.startsWith("builtin:"))
  );
}

/**
 * A template without these pictures, as the server leaves it: a tariff goes back to its
 * automatic one, a screen to the template's.
 */
export function withoutPictures(layout: CheckoutLayout, urls: ReadonlySet<string>): CheckoutLayout {
  if (![...uploadedPictures(layout)].some((url) => urls.has(url))) return layout;
  const gone = (url: string | undefined) => url !== undefined && urls.has(url);
  const cleaned = <T extends object>(value: T, field: keyof T): T => {
    const { [field]: url, ...rest } = value;
    return (gone(url as string | undefined) ? rest : value) as T;
  };
  const filled = <T extends object>(entries: [string, T][]) =>
    Object.fromEntries(entries.filter(([, value]) => Object.keys(value).length));
  return {
    ...cleaned(layout, "picture"),
    tariffs: filled(
      Object.entries(layout.tariffs).map(([key, look]) => [key, cleaned(look, "image")])
    ),
    scenarios: filled(
      Object.entries(layout.scenarios).map(([key, screen]) => [
        key,
        cleaned(screen || {}, "picture"),
      ])
    ),
  };
}
