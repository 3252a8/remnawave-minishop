<script lang="ts">
  import type { Snippet } from "svelte";
  import { FactList } from "$components/patterns/webapp/index.js";
  import { fitWords } from "../home/fitWords.js";
  import Card from "$components/ui/card.svelte";
  import { Gift } from "$components/ui/icons.js";
  import { rewardSentence } from "$lib/webapp/referralOffer";
  import type { ReferralState, Translate } from "$lib/webapp/types.js";
  import GlassFigure from "../parts/GlassFigure.svelte";
  import { friendSentence, friendsFact, receivedFacts, type ReferralWords } from "./referralView";

  // «The benefit» (a theme's view of the referral programme): what the customer gets for a
  // friend, over the whole card; then what the friend gets, the one action, who came and
  // what was received, the terms. Each is a group: close inside, clear of the next one.
  let {
    words,
    totals,
    joined = false,
    actions,
    terms,
    language,
    t,
  }: {
    words: ReferralWords;
    totals: ReferralState["received_reward_totals"];
    /** The blocks touch each other: nothing may stand out of the card. */
    joined?: boolean;
    actions: Snippet;
    terms: Snippet;
    language: string;
    t: Translate;
  } = $props();

  /** A shop that rewards only the friend says that large. */
  const theirs = $derived(!words.mine.length && words.friend.length > 0);
  const parts = $derived(theirs ? words.friend : words.mine);
  const main = $derived(parts[0]);
  const rest = $derived(rewardSentence(parts.slice(1), t));
  const friend = $derived(friendSentence(theirs ? { ...words, friend: [] } : words, t));
  const lead = $derived(
    `wa_referral_lead_${theirs ? "friend_" : ""}${words.once ? "first" : "each"}`
  );
  const facts = $derived([
    ...friendsFact(words.stats, t, language),
    ...receivedFacts(words.stats, totals, t, language),
  ]);
</script>

<Card class="referral-offer{joined ? ' is-joined' : ''}" data-part="invite.bonus">
  <div class="bonus-sheet" data-view="offer" {@attach fitWords}>
    <GlassFigure class="referral-offer-figure" standing name="builtin:people" {language} />
    <div class="bonus-group referral-offer-promise" data-group="promise">
      {#if main}
        <p class="referral-offer-lead">{t(lead)}</p>
        <p class={["referral-offer-figures", { "is-long": main.value.length > 9 }]}>
          {#if main.upto}<span class="referral-offer-upto">{t("wa_referral_upto_word")}</span
            >{/if}<b data-fit="line">{main.value}</b>
          <span class="referral-offer-unit">{main.unit}</span>
        </p>
        {#if rest}<p class="referral-offer-rest">{t("wa_referral_plus", { rest })}</p>{/if}
      {:else}
        <h2 class="bonus-title">{t("wa_referral_call")}</h2>
        <p class="bonus-note">{t("wa_referral_call_hint")}</p>
      {/if}
    </div>
    {#if friend}
      <p class="referral-friend" data-group="friend"><Gift size={18} /><span>{friend}</span></p>
    {/if}
    {@render actions()}
    {#if facts.length}<div data-group="result"><FactList items={facts} /></div>{/if}
    {@render terms()}
  </div>
</Card>
