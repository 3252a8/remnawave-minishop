<script lang="ts">
  import type { Snippet } from "svelte";
  import { slide } from "svelte/transition";
  import { ChevronDown, Settings } from "$components/ui/icons.js";
  import type { Translate } from "$lib/webapp/types.js";
  import ReferralChoice from "./ReferralChoice.svelte";

  // The last group of a view of the referral programme: the terms by tariff — under a line
  // or open, as the theme says (`referral_bonus_fold`), in the look it says
  // (`referral_bonus_list`) — and the kind of reward the customer chose.
  let {
    list = null,
    byTariff,
    folded,
    choice,
    saveChoice,
    t,
  }: {
    /** The rows of the terms; null for a shop without bonuses for purchases. */
    list?: Snippet | null;
    byTariff: boolean;
    folded: boolean;
    /** The kind of reward; "" where there is nothing to choose. */
    choice: string;
    saveChoice: (choice: "days" | "balance") => Promise<boolean>;
    t: Translate;
  } = $props();

  const ID = "referral-terms";
  let opened = $state(false);
  let choosing = $state(false);
  const open = $derived(!folded || opened);
  const title = $derived(t(byTariff ? "wa_referral_terms_tariffs" : "wa_referral_terms"));
</script>

{#if list || choice}
  <div class="referral-terms" data-group="terms">
    <div class="referral-terms-row">
      {#if list}
        {#if folded}
          <button
            class="referral-terms-open"
            type="button"
            aria-expanded={open}
            aria-controls={ID}
            onclick={() => (opened = !opened)}
          >
            <span>{title}</span><ChevronDown size={16} />
          </button>
        {:else}
          <strong class="referral-terms-title">{title}</strong>
        {/if}
      {/if}
      {#if choice}
        <button
          class="referral-terms-choice"
          type="button"
          title={t("wa_referral_choice_settings")}
          onclick={() => (choosing = true)}
        >
          <span>{t(`wa_referral_reward_${choice === "balance" ? "balance" : "days"}`)}</span>
          <Settings size={15} />
        </button>
      {/if}
    </div>
    {#if list && open}
      <div id={ID} class="referral-terms-list" transition:slide={{ duration: folded ? 220 : 0 }}>
        {@render list()}
      </div>
    {/if}
  </div>
{/if}
{#if choosing}
  <ReferralChoice {choice} onconfirm={saveChoice} onclose={() => (choosing = false)} {t} />
{/if}
