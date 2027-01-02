/**
 * What the customer's subscription needs now, for the views of a theme on the home screen
 * (webapp/home/views): the state they speak of and the one action that stands in the card.
 * While something has to be done that action takes the shop's main colour and the group of
 * buttons below stays calm (HomeActionsBlock); otherwise it is the quiet change of tariff.
 * The core's own card and the shop's «Compact home» do not ask.
 */
import type { HOME_CARE_ACTIONS, HOME_CARE_STATES } from "$lib/theme/homeComposition";
import type { HomeView } from "./homeView.svelte";
import { subscriptionState } from "./shellStates";
import { isSharedSubscription, isTrialSubscription } from "./subscriptionSources";

export type HomeState = (typeof HOME_CARE_STATES)[number];
export type HomeAction = (typeof HOME_CARE_ACTIONS)[number];
export type HomeCare = {
  state: HomeState;
  /** The end is near enough to be said in the colour of a warning. */
  soon: boolean;
  action: HomeAction | null;
  /** It is time to act: the action is the main one of the screen. */
  main: boolean;
};

export function homeCare(home: HomeView): HomeCare {
  const { subscription, input } = home;
  if (!subscription.active && isSharedSubscription(subscription))
    return { state: "ended", soon: false, action: "choose", main: true };
  if (!subscription.active) {
    const ended =
      home.subscriptionExpired || subscriptionState(subscription, home.nowMs) !== "none";
    return ended
      ? { state: "ended", soon: false, action: "renew", main: true }
      : { state: "none", soon: false, action: "choose", main: true };
  }
  // The owner pays for it: there is nothing to renew, change or add here.
  if (isSharedSubscription(subscription))
    return { state: "calm", soon: false, action: null, main: false };
  const trial = isTrialSubscription(subscription);
  // A renewal that comes by itself leaves nothing to do; a trial is short from its first day.
  const soon = trial
    ? home.subscriptionExpiringSoon
    : home.subscriptionExpiryWarning && !home.autoRenewEnabled;
  const change = home.showChangeTariff ? ("change" as const) : null;
  if (home.regularTrafficDepleted()) {
    // A tariff may sell no traffic: then its change is the way out.
    const topup = input.regularTrafficTopupUnlocked;
    return { state: "depleted", soon, action: topup ? "topup" : change, main: topup };
  }
  if (trial) return { state: "trial", soon, action: "choose", main: true };
  if (soon) return { state: "expiring", soon, action: "renew", main: true };
  return { state: "calm", soon, action: change, main: false };
}
