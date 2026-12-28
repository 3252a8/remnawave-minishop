<script lang="ts">
  import type { CheckoutSwitcher, TariffCardFact } from "$lib/checkout/layout.js";
  import type { Translate } from "$lib/webapp/types.js";
  import { checkoutFrame } from "../../parts/checkoutFrame.js";
  import { shownFacts, tariffFactLine, type CheckoutTariffOption } from "../checkoutTariffs.js";
  import { leadLetters } from "../../parts/leadPrint.js";
  import { limitCells } from "../plateCells.js";
  import { tariffScale } from "../plateScale.js";
  import { posterStyle, wordsStyle } from "../../parts/posterMotion.js";
  import type { PosterPager } from "../../parts/posterPager.svelte.js";
  import CheckoutBeside from "./CheckoutBeside.svelte";
  import CheckoutFigures from "./CheckoutFigures.svelte";
  import CheckoutMark from "../../parts/CheckoutMark.svelte";
  import CheckoutNames from "./CheckoutNames.svelte";
  import CheckoutPlate from "../../parts/CheckoutPlate.svelte";
  import CheckoutTurner from "./CheckoutTurner.svelte";

  // Tariffs as posters: the name over the window's picture, its words and big
  // numbers, and all the names in a row to choose from. All posters lie in one
  // cell, so the window keeps its height whichever is in front.
  let {
    tariffs,
    pictures,
    selectedKey,
    show,
    pager,
    figures = false,
    switcher,
    scale = false,
    note = "",
    animateValues = false,
    lang = "ru",
    t,
    onSelect,
  }: {
    tariffs: CheckoutTariffOption[];
    /** The picture of each tariff, in the same order. */
    pictures: readonly string[];
    selectedKey: string;
    show: readonly TariffCardFact[];
    pager: PosterPager;
    figures?: boolean;
    /** On a plate: how another tariff is chosen; missing = the strip of names. */
    switcher?: CheckoutSwitcher;
    /** On a plate: bars compare the tariffs by their traffic. */
    scale?: boolean;
    /** A line for every poster instead of the tariff's description. */
    note?: string;
    animateValues?: boolean;
    lang?: string;
    t: Translate;
    onSelect: (key: string) => void;
  } = $props();

  const mark = (tariff: CheckoutTariffOption) => ({
    label: show.includes("label") ? tariff.label : "",
    corner: show.includes("corner") ? tariff.corner : "",
  });
  const marked = $derived(
    tariffs.some((tariff) => Boolean(mark(tariff).label || mark(tariff).corner))
  );
  const index = $derived(
    Math.max(
      0,
      tariffs.findIndex((tariff) => tariff.key === selectedKey)
    )
  );

  function words(tariff: CheckoutTariffOption): string {
    return note || (show.includes("description") ? tariff.description : "");
  }

  const frame = checkoutFrame();
  const limits = (tariff: CheckoutTariffOption) => shownFacts(tariff.facts, show);

  function line(tariff: CheckoutTariffOption): string {
    return figures
      ? ""
      : limits(tariff)
          .map((fact) => tariffFactLine(fact, t, lang))
          .join(", ");
  }

  /** Words beside the name on a plate: the limits too when they have no cells. */
  const plateNote = (tariff: CheckoutTariffOption) =>
    // The dot stays with the words before it: a line never begins with one.
    [words(tariff), line(tariff)].filter(Boolean).join("\u00a0· ");
  /** The names over the numbers turn with the finger, and the numbers wait for the new tariff. */
  const turns = $derived(frame.plate === true && tariffs.length > 1 && switcher === "names");
  /** The bars are traffic: where it is not told, they would stand for nothing. */
  const bars = $derived(
    scale && figures && show.includes("traffic") ? tariffScale(tariffs, selectedKey) : null
  );
</script>

{#snippet names()}
  {#if tariffs.length > 1}
    <CheckoutNames {tariffs} {pictures} selectedIndex={index} {t} {onSelect} />
  {/if}
{/snippet}

{#if frame.plate}
  <div
    class={["co-poster is-plate", { "is-dragging": pager.dragging }]}
    data-motion={pager.motion}
    {@attach pager.swipe}
  >
    {#if tariffs.length > 1 && switcher === "neighbours"}
      <CheckoutBeside {tariffs} selectedIndex={index} {t} {onSelect} />
    {:else if !turns}{@render names()}{/if}
    <div class="co-plate">
      {#if turns}
        <CheckoutTurner
          {tariffs}
          selectedIndex={index}
          {pager}
          note={plateNote}
          {mark}
          {t}
          {onSelect}
        />
      {/if}
      <div class="co-poster-stack">
        {#each tariffs as tariff, place (tariff.key)}
          <div
            class="co-poster-page"
            aria-hidden={place === index ? undefined : "true"}
            style={turns
              ? posterStyle(place - index, pager.motion, 0)
              : wordsStyle(pager.offset(place), pager.motion, 12)}
          >
            <CheckoutPlate
              title={tariff.title}
              {...mark(tariff)}
              note={plateNote(tariff)}
              headless={turns}
              cells={figures ? limitCells(limits(tariff), Boolean(bars), t, lang) : []}
              scale={bars && tariffScale(tariffs, tariff.key)}
            />
          </div>
        {/each}
      </div>
    </div>
  </div>
{:else}
  <div
    class={["co-poster", { "is-dragging": pager.dragging }]}
    data-motion={pager.motion}
    style:--co-side={marked ? "104px" : null}
    {@attach pager.swipe}
  >
    <div class="co-lead-head">
      <div class="co-poster-stack" data-travel="100">
        {#each tariffs as tariff, place (tariff.key)}
          <b
            class={["co-lead-title co-poster-page", { "is-front": place === index }]}
            aria-hidden={place === index ? undefined : "true"}
            style={`--co-chars: ${leadLetters(tariff.title)}; ${posterStyle(pager.offset(place), pager.motion)}`}
          >
            <span>{tariff.title}</span>
          </b>
        {/each}
      </div>
      {#if marked}
        <div class="co-poster-stack is-marks">
          {#each tariffs as tariff, place (tariff.key)}
            <span
              class="co-poster-page"
              aria-hidden={place === index ? undefined : "true"}
              style={posterStyle(pager.offset(place), pager.motion)}
            >
              <CheckoutMark {...mark(tariff)} />
            </span>
          {/each}
        </div>
      {/if}
    </div>
    <div class="co-poster-stack">
      {#each tariffs as tariff, place (tariff.key)}
        <div
          class="co-poster-page"
          aria-hidden={place === index ? undefined : "true"}
          style={posterStyle(pager.offset(place), pager.motion)}
        >
          {#if words(tariff)}<p class="co-lead-text"><span>{words(tariff)}</span></p>{/if}
          {#if line(tariff)}<p class="co-lead-text"><span>{line(tariff)}</span></p>{/if}
          {#if figures && limits(tariff).length}
            <CheckoutFigures
              facts={limits(tariff)}
              animateValues={animateValues && place === index}
              named
              {lang}
              {t}
            />
          {/if}
        </div>
      {/each}
    </div>
    {@render names()}
  </div>
{/if}
