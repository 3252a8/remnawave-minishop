<script lang="ts">
  import type { ApiClient } from "$lib/webapp/publicApi";
  import type { HomeBannerDismissals } from "$lib/webapp/homeBannerDismissals.svelte";
  import type { HomeView } from "$lib/webapp/homeView.svelte";
  import type { LoginMethodLink, LoginMethodReward } from "$lib/webapp/rewardPresentation";
  import type { ReferralState, Translate, VoidAction } from "$lib/webapp/types.js";
  import HomeLoginRewards from "../HomeLoginRewards.svelte";
  import SurveyCards from "../SurveyCards.svelte";

  // Offers of the home screen: rewards for a way to sign in or an invitation, and surveys.
  let {
    home,
    account,
    language,
    dismissals,
    loginMethodRewards,
    loginMethodLink,
    referral,
    linkTelegramBusy,
    linkTelegramAndClaimReferralWelcome,
    surveyApi,
    routePrefix,
    onSurveyClosed,
    t,
  }: {
    home: HomeView;
    account: string;
    language: string;
    dismissals: HomeBannerDismissals;
    loginMethodRewards?: LoginMethodReward[];
    loginMethodLink: LoginMethodLink;
    referral: ReferralState;
    linkTelegramBusy: boolean;
    linkTelegramAndClaimReferralWelcome: VoidAction;
    surveyApi?: ApiClient["api"];
    routePrefix: string;
    onSurveyClosed: VoidAction;
    t: Translate;
  } = $props();
</script>

<HomeLoginRewards
  rewards={loginMethodRewards}
  link={loginMethodLink}
  {language}
  {dismissals}
  referral={!home.subscription.active && home.referralWelcomeRequiresTelegram
    ? {
        days: Number(referral.welcome_bonus_days || 0),
        busy: linkTelegramBusy,
        claim: linkTelegramAndClaimReferralWelcome,
      }
    : undefined}
  {t}
/>
{#if surveyApi}<SurveyCards
    api={surveyApi}
    {account}
    {t}
    {routePrefix}
    {language}
    {dismissals}
    onclosed={onSurveyClosed}
  />{/if}
