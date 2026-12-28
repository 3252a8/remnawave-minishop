<script lang="ts">
  import type { Snippet } from "svelte";
  import { FactList } from "$components/patterns/webapp/index.js";
  import Card from "$components/ui/card.svelte";
  import { CreditCard, Send, UserPlus } from "$components/ui/icons.js";
  import { unitPluralBucket } from "$lib/webapp/plurals";
  import { rewardSentence } from "$lib/webapp/referralOffer";
  import type { ReferralState, Translate } from "$lib/webapp/types.js";
  import { receivedFacts, type ReferralWords } from "./referralView";

  // «The road of friends» (a theme's view of the referral programme): the three stops of a
  // friend — the link, the coming, the purchase — with what each gives and how many friends
  // are there. The road is filled as far as somebody has gone; the next stop is outlined.
  let {
    words,
    totals,
    actions,
    terms,
    language,
    t,
  }: {
    words: ReferralWords;
    totals: ReferralState["received_reward_totals"];
    actions: Snippet;
    terms: Snippet;
    language: string;
    t: Translate;
  } = $props();

  const invited = $derived(Math.max(words.stats.invited, words.stats.paid));
  const paid = $derived(words.stats.paid);
  const waiting = $derived(invited - paid);
  const facts = $derived(receivedFacts(words.stats, totals, t, language));
  const theirs = $derived(rewardSentence(words.friend, t));
  const mine = $derived(rewardSentence(words.mine, t));
  const how = $derived(t(words.once ? "wa_referral_road_first" : "wa_referral_road_each"));
  /** How far the friends have gone: 0 — nobody, 1 — came, 2 — bought. */
  const gone = $derived(paid ? 2 : invited ? 1 : 0);
  const stop = (index: number) => {
    if (index <= gone && gone) return "is-done";
    return index === (gone ? gone + 1 : 0) ? "is-next" : "";
  };
</script>

<Card class="referral-road" data-part="invite.bonus">
  <div class="bonus-sheet" data-view="road">
    <header class="referral-road-head">
      <h2 class="bonus-title">{t("wa_referral_road_title")}</h2>
      {#if waiting}
        <span class="bonus-note"
          >{t(`wa_referral_road_waiting_${unitPluralBucket(waiting, language)}`, {
            count: waiting,
          })}</span
        >
      {/if}
    </header>
    <ol class="referral-road-stops">
      <li class={["referral-road-stop", stop(0)]}>
        <span class="referral-road-node"><Send size={18} /></span>
        <div class="referral-road-words"><strong>{t("wa_referral_road_send")}</strong></div>
        <div class="referral-road-more">{@render actions()}</div>
      </li>
      <li class={["referral-road-stop", stop(1)]}>
        <span class="referral-road-node"><UserPlus size={18} /></span>
        <div class="referral-road-words">
          <strong>{t("wa_referral_road_came")}</strong>
          {#if words.gift}
            <span>{t("wa_referral_road_theirs", { reward: words.gift })}</span>
          {/if}
        </div>
        {#if invited}<b class="referral-road-count">{invited}</b>{/if}
      </li>
      <li class={["referral-road-stop", stop(2)]}>
        <span class="referral-road-node"><CreditCard size={18} /></span>
        <div class="referral-road-words">
          <strong>{t("wa_referral_road_bought")}</strong>
          {#if mine}
            <span class="is-mine">{t("wa_referral_road_mine", { reward: mine })} {how}</span>
          {/if}
          {#if theirs}
            <span
              >{t("wa_referral_road_theirs", { reward: theirs })}{#if !mine}{" "}{how}{/if}</span
            >
          {/if}
        </div>
        {#if paid}<b class="referral-road-count">{paid}</b>{/if}
      </li>
    </ol>
    {#if facts.length}
      <div class="referral-road-got" data-group="result">
        <span class="bonus-note">{t("wa_referral_got")}</span>
        <FactList items={facts} />
      </div>
    {/if}
    {@render terms()}
  </div>
</Card>
