<script lang="ts">
  import type { Snippet } from "svelte";
  import { FactList } from "$components/patterns/webapp/index.js";
  import QrCodeTile from "$components/patterns/webapp/QrCodeTile.svelte";
  import Card from "$components/ui/card.svelte";
  import { rewardSentence } from "$lib/webapp/referralOffer";
  import type { ReferralState, Translate } from "$lib/webapp/types.js";
  import { friendsFact, receivedFacts, type ReferralWords } from "./referralView";

  // «The invitation» (a theme's view of the referral programme): a letter in its envelope.
  // The sheet speaks to the friend, with the code to scan from the screen; the envelope
  // says what the customer gets and holds the action.
  let {
    words,
    totals,
    link,
    brand,
    actions,
    terms,
    language,
    t,
  }: {
    words: ReferralWords;
    totals: ReferralState["received_reward_totals"];
    link: string;
    brand: string;
    actions: Snippet;
    terms: Snippet;
    language: string;
    t: Translate;
  } = $props();

  const later = $derived(rewardSentence(words.friend, t));
  /** One thing alone is told with what it is of: «7 days of subscription». */
  const only = $derived(
    words.friend.length === 1 && !words.friend[0].upto
      ? `${words.friend[0].value} ${words.friend[0].unit}`
      : later
  );
  const mine = $derived(rewardSentence(words.mine, t));
  const title = $derived(
    words.gift || later
      ? t("wa_referral_letter_gift", { reward: words.gift || only })
      : t("wa_referral_letter_join")
  );
  const more = $derived(
    !later
      ? ""
      : words.welcome
        ? t("wa_referral_letter_more", { reward: later })
        : t("wa_referral_letter_bought")
  );
  const facts = $derived([
    ...friendsFact(words.stats, t, language),
    ...receivedFacts(words.stats, totals, t, language),
  ]);
</script>

<div class="referral-invite-set">
  <Card class="referral-letter" data-part="invite.letter" data-group="letter">
    <div class="referral-letter-words">
      <span class="referral-letter-from">{t("wa_referral_letter_from", { brand })}</span>
      <strong class="referral-letter-title">{title}</strong>
      {#if more}<span class="referral-letter-more">{more}</span>{/if}
    </div>
    {#if link}
      <div class="referral-invite-qr"><QrCodeTile value={link} alt={t("wa_referral_qr_alt")} /></div
      >
    {/if}
  </Card>
  <Card class="referral-envelope" data-part="invite.bonus">
    <svg
      class="referral-envelope-flap"
      viewBox="0 0 100 10"
      preserveAspectRatio="none"
      aria-hidden="true"><path d="M0 0 50 10 100 0" /></svg
    >
    <div class="bonus-sheet" data-view="invite">
      {#if mine}
        <p class="referral-letter-mine" data-group="promise">
          <span>{t(words.once ? "wa_referral_letter_first" : "wa_referral_letter_each")}</span>
          <strong>{mine}</strong>
        </p>
      {/if}
      {@render actions()}
      {#if facts.length}<div data-group="result"><FactList items={facts} /></div>{/if}
      {@render terms()}
    </div>
  </Card>
</div>
