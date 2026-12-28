<script lang="ts">
  import { ArrowDownUp, Gem, Smartphone } from "$components/ui/icons.js";
  import type { TariffCardFact } from "$lib/checkout/layout.js";
  import type { Translate } from "$lib/webapp/types.js";
  import {
    accentInk,
    accentTone,
    shownFacts,
    tariffFactLine,
    tariffFactText,
    type CheckoutTariffOption,
  } from "../checkoutTariffs.js";
  import { longestWord } from "../../parts/leadPrint.js";
  import CheckoutFigures from "./CheckoutFigures.svelte";
  import CheckoutRibbon from "./CheckoutRibbon.svelte";
  import CheckoutTariffPicture from "./CheckoutTariffPicture.svelte";

  let {
    tariff,
    show,
    active = false,
    overflow = false,
    figures = false,
    ribbon = false,
    animateValues = false,
    size = "large",
    lang = "ru",
    t,
  }: {
    tariff: CheckoutTariffOption;
    show: readonly TariffCardFact[];
    active?: boolean;
    overflow?: boolean;
    /** Devices and traffic as two big numbers instead of rows. */
    figures?: boolean;
    /** A gift ribbon; it takes the place of the label. */
    ribbon?: boolean;
    animateValues?: boolean;
    size?: "large" | "small";
    lang?: string;
    t: Translate;
  } = $props();

  const facts = $derived(shownFacts(tariff.facts, show));
  const big = $derived(figures ? facts.filter((fact) => fact.kind !== "premium_traffic") : []);
  const rows = $derived(facts.filter((fact) => !big.includes(fact)));
  const showImage = $derived(show.includes("image"));
  const description = $derived(show.includes("description") ? tariff.description : "");
  const label = $derived(!ribbon && show.includes("label") ? tariff.label : "");
  const corner = $derived(show.includes("corner") ? tariff.corner : "");
</script>

<span
  class={[
    "co-tariff-card",
    {
      "is-active": active,
      "is-small": size === "small",
      "has-picture": showImage,
      "has-overflow": overflow && showImage,
      "has-ribbon": ribbon,
      "has-marks": Boolean(label || corner),
      "has-description": Boolean(description),
    },
  ]}
  data-tone={accentTone(tariff.accent)}
  style:--tariff-accent={tariff.accent || null}
  style:--tariff-ink={accentInk(tariff.accent) || null}
>
  {#if corner}
    <span class="co-tariff-corner is-top" aria-hidden="true">{corner}</span>
    <span class="co-tariff-corner is-bottom" aria-hidden="true">{corner}</span>
  {/if}
  {#if showImage}
    <span class="co-tariff-picture" aria-hidden="true">
      <CheckoutTariffPicture image={tariff.image} name={tariff.title} accent={tariff.accent} />
    </span>
  {/if}
  {#if ribbon}
    <CheckoutRibbon />
  {:else if label}
    <span class="co-tariff-label">{label}</span>
  {/if}
  <span class="co-tariff-name" style:--co-word={longestWord(tariff.title)}>{tariff.title}</span>
  {#if description}<span class="co-tariff-description">{description}</span>{/if}
  {#if big.length}
    <CheckoutFigures facts={big} animateValues={animateValues && active} {lang} {t} />
  {/if}
  {#if rows.length}
    <span class="co-tariff-facts">
      {#each rows as fact (fact.kind)}
        <span class={["co-tariff-fact", { "is-grown": fact.grown }]}>
          {#if fact.kind === "devices"}
            <Smartphone size={14} />
          {:else if fact.kind === "premium_traffic"}
            <Gem size={14} />
          {:else}
            <ArrowDownUp size={14} />
          {/if}
          <!-- "50 GB" under "150 GB" says nothing: premium traffic is named. -->
          {fact.kind === "premium_traffic"
            ? tariffFactLine(fact, t, lang)
            : tariffFactText(fact, t, lang)}
        </span>
      {/each}
    </span>
  {/if}
  {#if show.includes("from_price") && tariff.fromPrice}
    <span class="co-tariff-price">
      <b>{tariff.fromPrice}</b>
      {#if tariff.fromSuffix}<small>{tariff.fromSuffix}</small>{/if}
    </span>
  {/if}
</span>
