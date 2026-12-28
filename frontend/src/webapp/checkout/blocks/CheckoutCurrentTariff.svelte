<script lang="ts">
  import type { CheckoutTerm } from "$lib/checkout/endDate.js";
  import { termBarShare } from "../../parts/termBar.js";
  import type { TariffCardFact } from "$lib/checkout/layout.js";
  import type { Translate } from "$lib/webapp/types.js";
  import { accentTone, tariffFactLine, type CheckoutTariffOption } from "../checkoutTariffs.js";
  import { longestWord } from "../../parts/leadPrint.js";
  import { checkoutFrame } from "../../parts/checkoutFrame.js";
  import type { PlateCell } from "../../parts/plate.js";
  import { limitCells } from "../plateCells.js";
  import CheckoutFigures from "./CheckoutFigures.svelte";
  import CheckoutLead from "../../parts/CheckoutLead.svelte";
  import CheckoutTariffPicture from "./CheckoutTariffPicture.svelte";

  // The tariff a customer renews: its limits with the add-ons chosen now, and
  // how long the subscription lasts today and after the payment. It stands in
  // for the limits block, so it names every limit, whatever the cards show.
  let {
    view,
    tariff,
    show,
    term,
    animateValues = false,
    lang = "ru",
    t,
  }: {
    view: "row" | "card" | "poster";
    tariff: CheckoutTariffOption;
    /** Only the picture, the caption and the sign are a choice of the template here. */
    show: readonly TariffCardFact[];
    /** Missing for a subscription counted in gigabytes: it has no dates. */
    term: CheckoutTerm | null;
    animateValues?: boolean;
    lang?: string;
    t: Translate;
  } = $props();

  const frame = checkoutFrame();
  const card = $derived(view === "card" || view === "poster");
  const poster = $derived(view === "poster");
  const big = $derived(card ? tariff.facts.filter((fact) => fact.kind !== "premium_traffic") : []);
  const line = $derived(tariff.facts.filter((fact) => !big.includes(fact)));
  /** A poster names the limits only when add-ons change them, or there are no dates to show. */
  const grown = $derived(tariff.facts.some((fact) => fact.grown));
  const picture = $derived(show.includes("image"));
  const dated = $derived(Boolean(term && (term.now || term.until)));

  // The card names each date above it, the row has one line for both.
  const now = $derived.by(() => {
    if (!term) return { label: "", date: "" };
    if (term.forever) {
      return {
        label: card ? t("wa_co_term_label") : "",
        date: t("wa_sub_term_forever"),
      };
    }
    if (card) {
      return { label: t(term.ended ? "wa_co_term_ended" : "wa_co_term_now"), date: term.now };
    }
    const key = term.ended ? "wa_co_term_ended_on" : "wa_co_until";
    return { label: "", date: term.now && t(key, { date: term.now }) };
  });
  const next = $derived({
    label: card ? t("wa_co_term_next") : "",
    date: card ? term?.until || "" : term?.until && t("wa_co_until", { date: term.until }),
  });

  const limits = $derived(tariff.facts.map((fact) => tariffFactLine(fact, t, lang)).join(", "));
  /** On a plate the limits stand beside the name, and the dates have the cells. */
  const cells = $derived.by((): PlateCell[] => {
    if (!dated) return limitCells(tariff.facts, false, t, lang);
    const dates = [
      { key: "now", label: now.label, value: now.date },
      { key: "next", label: next.label, value: next.date || "", next: true },
    ];
    return dates.filter((cell) => cell.value);
  });
</script>

{#snippet terms()}
  <div class="co-current-dates">
    {#if now.date}
      <span class="co-current-date">
        {#if now.label}<small>{now.label}</small>{/if}
        <b>{now.date}</b>
      </span>
    {/if}
    {#if poster && now.date && next.date}<span class="co-current-arrow" aria-hidden="true">→</span
      >{/if}
    {#if next.date}
      <span class="co-current-date is-next">
        {#if next.label}<small>{next.label}</small>{/if}
        <b>{next.date}</b>
      </span>
    {/if}
  </div>
  {#if next.date}
    <div
      class="co-term-bar"
      aria-hidden="true"
      style:--co-term-now={(term ? termBarShare(term) : 0).toFixed(4)}
    ></div>
  {/if}
{/snippet}

{#if poster}
  <CheckoutLead
    title={tariff.title}
    tag={t("wa_co_current_tariff")}
    label={show.includes("label") ? tariff.label : ""}
    corner={show.includes("corner") ? tariff.corner : ""}
    text={dated && !grown && !frame.plate ? "" : limits}
    note={[t("wa_co_current_tariff"), dated ? limits : ""].filter(Boolean).join("\n")}
    {cells}
  >
    {#if dated}<div class="co-current-term is-poster">{@render terms()}</div>{/if}
  </CheckoutLead>
{:else}
  <div
    class={["co-current", { "is-card": card, "is-row": !card, "has-picture": picture }]}
    data-tone={accentTone(tariff.accent)}
    style:--tariff-accent={tariff.accent || null}
  >
    <div class="co-current-tariff">
      {#if picture}
        <span class="co-current-picture" aria-hidden="true">
          <CheckoutTariffPicture image={tariff.image} name={tariff.title} accent={tariff.accent} />
        </span>
      {/if}
      {#if card}<span class="co-current-caption">{t("wa_co_current_tariff")}</span>{/if}
      <b class="co-current-name" style:--co-word={longestWord(tariff.title)}>{tariff.title}</b>
      {#if frame.pictured && show.includes("label") && tariff.label}
        <span class="co-pill">{tariff.label}</span>
      {/if}
      {#if big.length}<CheckoutFigures facts={big} {animateValues} {lang} {t} />{/if}
      {#if line.length}
        <span class="co-current-facts">
          {#each line as fact, index (fact.kind)}
            {index ? " · " : ""}<span class={{ "is-grown": fact.grown }}
              >{tariffFactLine(fact, t, lang)}</span
            >
          {/each}
        </span>
      {/if}
    </div>
    {#if dated}
      <div class="co-current-term">{@render terms()}</div>
    {/if}
  </div>
{/if}
