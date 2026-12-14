/**
 * Everything a purchase drawn from a checkout template needs and the classic
 * windows do not: one chunk, loaded by `checkoutTemplate.svelte.ts`. Code of the
 * first load reaches these only through `checkoutWindows()`; importing one of
 * them directly there brings all of it back into every shop's start.
 */
export { default as AddonPurchaseWindow } from "./AddonPurchaseWindow.svelte";
export { default as CheckoutWindow } from "./CheckoutWindow.svelte";
export { default as TariffChangeWindow } from "./TariffChangeWindow.svelte";
export { default as CheckoutAddonStepper } from "./blocks/CheckoutAddonStepper.svelte";
export { default as CheckoutDelivery } from "./blocks/CheckoutDelivery.svelte";
export { default as CheckoutMethodChoice } from "./blocks/CheckoutMethodChoice.svelte";
export { default as CheckoutMoney } from "./blocks/CheckoutMoney.svelte";
export { default as CheckoutPeriodChoice } from "./blocks/CheckoutPeriodChoice.svelte";
export { default as CheckoutPromoDisclosure } from "./blocks/CheckoutPromoDisclosure.svelte";
export { default as CheckoutTopupAmount } from "./blocks/CheckoutTopupAmount.svelte";
export { default as CheckoutTopupHero } from "./blocks/CheckoutTopupHero.svelte";
export { default as CheckoutTopupStrip } from "./blocks/CheckoutTopupStrip.svelte";
export { default as CheckoutTopupSum } from "./blocks/CheckoutTopupSum.svelte";
export { default as CheckoutTotal } from "./blocks/CheckoutTotal.svelte";

export { deviceAddonLimit, trafficAddonLimit } from "./addonResult.js";
export { checkoutCardAttributes, checkoutDialogVariant } from "./checkoutCard.js";
export { createCheckoutLayoutState } from "./checkoutLayoutState.svelte.js";
export { installCheckoutStyles } from "./checkoutStyles.js";
export { periodShortLabel, priceMethod, wholeUnitPlan } from "./checkoutTariffs.js";
export { checkoutBarDetail, checkoutLayoutSubtitle } from "./checkoutWindowText.js";
export { checkoutLayoutFromConfig, preloadCheckoutImages } from "$lib/checkout/configLayout.js";
export { checkoutEndDateText, checkoutTerm, currentEndDateText } from "$lib/checkout/endDate.js";
export {
  currentCheckoutDevice,
  isClassicCheckoutLayout,
  isTrafficPlan,
  localizedText,
  periodBadgeIndex,
  resolveCheckoutScenario,
  rollsValues,
} from "$lib/checkout/resolve.js";
