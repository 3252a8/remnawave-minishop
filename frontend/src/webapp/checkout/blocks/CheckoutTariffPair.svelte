<script lang="ts">
  import { ArrowRight } from "$components/ui/icons.js";
  import type { TariffCardFact } from "$lib/checkout/layout.js";
  import type { Translate } from "$lib/webapp/types.js";
  import {
    shownFacts,
    tariffFactLine,
    tariffFactText,
    type CheckoutTariffFact,
    type CheckoutTariffOption,
  } from "../checkoutTariffs.js";
  import { longestWord } from "../../parts/leadPrint.js";
  import { radioGroupKeys } from "../../parts/radioGroupKeys.js";
  import CheckoutTariffPicture from "./CheckoutTariffPicture.svelte";

  // A tariff change as two cards: the customer's tariff, an arrow and the new
  // one. With more than one target the choice stands under the cards.
  let {
    current = null,
    targets,
    selectedKey,
    show,
    overflow = false,
    limits = false,
    lang = "ru",
    t,
    onSelect,
  }: {
    current?: CheckoutTariffOption | null;
    targets: CheckoutTariffOption[];
    selectedKey: string;
    show: readonly TariffCardFact[];
    /** The pictures rise above the cards' top edges. */
    overflow?: boolean;
    /** Name the new tariff's limits on its card: the screen has no comparison. */
    limits?: boolean;
    lang?: string;
    t: Translate;
    onSelect: (key: string) => void;
  } = $props();

  const target = $derived(targets.find((item) => item.key === selectedKey) || targets[0] || null);
  const pictures = $derived(show.includes("image"));

  /**
   * What was chosen before goes out, then the next one comes: the card is never empty,
   * and two texts do not lie one over the other. One that is chosen again on its way out
   * turns back from there.
   */
  function turn(content: Element) {
    const card = getComputedStyle(content.parentElement!);
    return {
      duration: Number.parseFloat(card.transitionDuration) * 1000 || 0,
      css: (t: number) => `opacity: ${Math.max(0, (t - 0.4) / 0.6)}`,
    };
  }

  function description(tariff: CheckoutTariffOption): string {
    return show.includes("description") ? tariff.description : "";
  }

  // Three short names share a row of a phone, longer ones go two by two.
  const columns = $derived(
    targets.length === 3 && targets.every((tariff) => longestWord(tariff.title) < 10) ? 3 : 2
  );

  /** "150 GB" needs no name, premium traffic does: its gigabytes look the same. */
  function factText(fact: CheckoutTariffFact): string {
    return fact.kind === "premium_traffic"
      ? tariffFactLine(fact, t, lang)
      : tariffFactText(fact, t, lang);
  }
</script>

{#snippet picture(tariff: CheckoutTariffOption)}
  {#if show.includes("corner") && tariff.corner}
    <i class="co-sign is-corner" aria-hidden="true">{tariff.corner}</i>
  {/if}
  {#if pictures}
    <span class="co-pair-picture" aria-hidden="true">
      <CheckoutTariffPicture image={tariff.image} name={tariff.title} accent={tariff.accent} />
    </span>
  {/if}
{/snippet}

{#snippet lines(tariff: CheckoutTariffOption)}
  {#each shownFacts(tariff.facts, show) as fact (fact.kind)}
    <span class="co-pair-fact">{factText(fact)}</span>
  {/each}
{/snippet}

{#snippet name(tariff: CheckoutTariffOption)}
  <b class="co-pair-name" style:--co-word={longestWord(tariff.title)}>{tariff.title}</b>
  {#if show.includes("label") && tariff.label}<span class="co-pill">{tariff.label}</span>{/if}
{/snippet}

{#snippet offer(tariff: CheckoutTariffOption)}
  <span class="co-pair-kicker">{t("wa_tariff_change_targets_title")}</span>
  {@render name(tariff)}
  {#if description(tariff)}<span class="co-pair-description">{description(tariff)}</span>{/if}
  {#if limits || !description(tariff)}{@render lines(tariff)}{/if}
{/snippet}

{#if target}
  <div class={["co-pair", { "has-pictures": pictures, "has-overflow": pictures && overflow }]}>
    {#if current}
      <div class="co-pair-card is-current" style:--tariff-accent={current.accent || null}>
        {@render picture(current)}
        <span class="co-pair-kicker">{t("wa_co_pair_current")}</span>
        {@render name(current)}
        {@render lines(current)}
      </div>
      <span class="co-pair-arrow" aria-hidden="true"><ArrowRight size={20} /></span>
    {/if}
    <div class="co-pair-card is-target" style:--tariff-accent={target.accent || null}>
      {#key target.key}
        <div class="co-pair-content" transition:turn>
          {@render picture(target)}
          {@render offer(target)}
        </div>
      {/key}
      <!-- The words of every target in the same place, unseen: the card is as high as the
           longest of them, so the choice below stays under the finger. -->
      {#if targets.length > 1}
        {#each targets as tariff (tariff.key)}
          <div class="co-pair-content is-ghost" aria-hidden="true">
            {#if pictures}<span class="co-pair-picture"></span>{/if}
            {@render offer(tariff)}
          </div>
        {/each}
      {/if}
    </div>
  </div>
  {#if targets.length > 1}
    <div
      class="co-pair-choice"
      data-columns={columns}
      role="radiogroup"
      aria-label={t("wa_tariff_change_targets_title")}
      {@attach radioGroupKeys}
    >
      {#each targets as tariff (tariff.key)}
        <button
          type="button"
          role="radio"
          aria-checked={tariff.key === target.key}
          class={{ "is-active": tariff.key === target.key }}
          style:--tariff-accent={tariff.accent || null}
          onclick={() => onSelect(tariff.key)}
        >
          {tariff.title}
        </button>
      {/each}
    </div>
  {/if}
{/if}
