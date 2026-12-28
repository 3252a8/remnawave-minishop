/**
 * How the tariffs of a shop look in a template, wherever the editor shows them: the
 * picture a customer sees, chosen or given by the template itself, and the facts that
 * have to be on for a new picture, caption or corner mark to be seen at all.
 */
import {
  CHECKOUT_SCENARIOS,
  TARIFF_CARD_FACTS,
  type CheckoutLayout,
  type CheckoutScenario,
  type CheckoutTariffAppearance,
  type TariffCardFact,
} from "$lib/checkout/layout";
import { automaticPicture } from "$lib/appearance/art/pictures";
import type { CheckoutPreviewPlan } from "$lib/checkout/previewTariffs";
import type { TariffAppearance } from "$lib/checkout/tariffAppearance.svelte";
import { tariffLookKey } from "./checkoutLayoutEditor";
import { cardFacts, updateBlock } from "./checkoutLayoutEditorBlocks";
import { editBlocks, type EditedTemplate } from "./checkoutEdits";
import { BASE_SCREEN, screenBlocks } from "./checkoutScreens";

/** What a template gives a tariff without a picture: a glass figure, a drawing or nothing. */
export type AutomaticPictures = "glass" | "flat" | null;

/** A screen's own background comes first, then any other of the template. */
export function automaticPictures(
  layout: CheckoutLayout,
  screen: CheckoutScenario = BASE_SCREEN
): AutomaticPictures {
  const screens = [layout.scenarios[screen], layout, ...Object.values(layout.scenarios)];
  for (const { backdrop } of screens.map((item) => item || {})) {
    if (backdrop === "object") return "glass";
    if (backdrop === "picture") return "flat";
  }
  return null;
}

export type TariffLook = {
  key: string;
  name: string;
  accent: string;
  /** What the customer sees; empty where a sign with the first letter stands. */
  picture: string;
  /** The owner has set this picture; otherwise the template gave it. */
  chosen: boolean;
  /** The chosen one is not in this shop any more: the customer sees the template's. */
  missing: boolean;
  /** What the template gives where nothing is chosen. */
  automatic: string;
};

type Tariff = { key: string; legacyKeys: readonly string[]; name: string };

const lookOf = (layout: CheckoutLayout, { key, legacyKeys }: Tariff) =>
  layout.tariffs[tariffLookKey(layout.tariffs, key, legacyKeys)] || {};

/** The looks in use: one of a tariff no longer sold only waits for it. */
function usedLooks(layout: CheckoutLayout, tariffs: readonly Tariff[]): CheckoutTariffAppearance[] {
  return tariffs.length
    ? tariffs.map((tariff) => lookOf(layout, tariff))
    : Object.values(layout.tariffs);
}

/**
 * The tariffs with the pictures they have now. `order` lists the tariffs of the shop
 * window: the template gives its pictures by their places, and a tariff that is not
 * there gets the one after the last, as in the window itself.
 */
export function tariffLooks(
  layout: CheckoutLayout,
  tariffs: readonly Tariff[],
  order: readonly string[],
  screen: CheckoutScenario = BASE_SCREEN,
  absent: ReadonlySet<string> = new Set()
): TariffLook[] {
  const kind = automaticPictures(layout, screen);
  return tariffs.map((tariff) => {
    const { key, name } = tariff;
    const look = lookOf(layout, tariff);
    const place = order.indexOf(key);
    const missing = Boolean(look.image) && absent.has(look.image!);
    const automatic = kind
      ? automaticPicture(place < 0 ? order.length : place, kind === "glass")
      : "";
    return {
      key,
      name,
      accent: look.accent || "",
      picture: look.image && !missing ? look.image : automatic,
      chosen: Boolean(look.image),
      missing,
      automatic,
    };
  });
}

/**
 * The facts there is something to say for: a caption or a mark of some tariff, and what
 * the shop's tariffs have. Without plans the preview draws its own tariffs, which do.
 */
export function knownFacts(
  layout: CheckoutLayout,
  tariffs: readonly Tariff[],
  plans: readonly CheckoutPreviewPlan[]
): ReadonlySet<TariffCardFact> {
  const looks = usedLooks(layout, tariffs);
  const premium = (plan: CheckoutPreviewPlan) =>
    plan.premium_unlimited || Number(plan.premium_monthly_gb) > 0;
  const absent: Partial<Record<TariffCardFact, boolean>> = {
    label: !looks.some((look) => look.label),
    corner: !looks.some((look) => look.corner),
    description: plans.length > 0 && !plans.some((plan) => plan.tariff_description),
    premium: plans.length > 0 && !plans.some(premium),
  };
  return new Set(TARIFF_CARD_FACTS.filter((fact) => !absent[fact]));
}

const FACT_OF = { image: "image", label: "label", corner: "corner" } as const;

/**
 * A picture, caption or mark is seen as soon as it is set, in the view of now and in the
 * next one tried: the first of its kind, or one that no screen shows (a copy made before
 * posters had captions) is switched on everywhere. While some screen shows it, the owner's
 * choice for the others stands.
 */
export function showNewFacts(
  template: EditedTemplate,
  patch: Partial<CheckoutTariffAppearance>,
  tariffs: readonly Tariff[]
): EditedTemplate {
  const looks = usedLooks(template.layout, tariffs);
  const facts = (Object.keys(FACT_OF) as (keyof typeof FACT_OF)[]).filter(
    (name) =>
      patch[name] &&
      (!looks.some((look) => look[name]) || !isShownAnywhere(template.layout, FACT_OF[name]))
  );
  return facts.reduce((next, name) => withFact(next, FACT_OF[name]), template);
}

function isShownAnywhere(layout: CheckoutLayout, fact: TariffCardFact): boolean {
  return CHECKOUT_SCENARIOS.some((screen) =>
    screenBlocks(layout, screen).some(
      (block) => block.type === "tariffs" && cardFacts(block).includes(fact)
    )
  );
}

function withFact(template: EditedTemplate, fact: TariffCardFact): EditedTemplate {
  // Purchase first: the screens that repeat it have the fact then too.
  return [BASE_SCREEN, ...CHECKOUT_SCENARIOS].reduce((next, screen) => {
    const blocks = screenBlocks(next.layout, screen);
    const at = blocks.findIndex((block) => block.type === "tariffs");
    const block = blocks[at];
    if (!block || cardFacts(block).includes(fact)) return next;
    const show = [...cardFacts(block), fact];
    return editBlocks(next, screen, updateBlock(blocks, at, { show }));
  }, template);
}

/**
 * A template's tariff looks as the tariffs keep them (`appearance`), for «Move to
 * Tariffs»: by the shop's current keys (a look kept under a former key goes with its
 * tariff), the picture as the tariff's picture, the figure left to the tariff.
 */
export function tariffAppearancesOf(
  looks: CheckoutLayout["tariffs"],
  tariffs: readonly { key: string; legacyKeys: readonly string[] }[]
): Record<string, TariffAppearance> {
  const moved: Record<string, TariffAppearance> = {};
  for (const tariff of tariffs) {
    const look = looks[tariffLookKey(looks, tariff.key, tariff.legacyKeys)];
    if (!look) continue;
    const appearance: TariffAppearance = {};
    if (look.image) appearance.picture = look.image;
    if (look.accent) appearance.accent = look.accent;
    if (look.label && Object.keys(look.label).length) appearance.label = look.label;
    if (look.corner) appearance.corner = look.corner;
    if (Object.keys(appearance).length) moved[tariff.key] = appearance;
  }
  return moved;
}
