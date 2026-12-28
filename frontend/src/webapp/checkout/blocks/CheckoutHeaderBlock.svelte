<script lang="ts">
  import { ArrowLeft, X } from "$components/ui/icons.js";
  import type { Translate } from "$lib/webapp/types.js";
  import { prefersReducedMotion } from "svelte/motion";
  import { cubicOut } from "svelte/easing";
  import { captionLines, WIDE_CAPTION_LINE } from "../../parts/leadPrint.js";

  let {
    view = "bar",
    title,
    subtitle = "",
    back,
    onclose,
    count = null,
    number = "",
    total = "",
    wideCaption = false,
    stepIndex = -1,
    stepCount = 0,
    stepName = "",
    t,
  }: {
    view?: string;
    title: string;
    subtitle?: string;
    back?: () => void;
    /** caption: a cross at the right edge, where the window itself draws none. */
    onclose?: () => void;
    /** caption: which of the posters is in front. */
    count?: { index: string; total: string } | null;
    /** caption: the number of the tariff in the store, at the other end of the line. */
    number?: string;
    /** caption: how many there are, after the number; then nothing else counts them. */
    total?: string;
    /** caption: the line has more room, for the number beside it is small. */
    wideCaption?: boolean;
    stepIndex?: number;
    stepCount?: number;
    stepName?: string;
    t: Translate;
  } = $props();

  /** Another tariff may have a step more or less: its line grows in, the others make room. */
  function line(node: HTMLElement) {
    const gap = Number.parseFloat(getComputedStyle(node.parentElement!).columnGap) || 0;
    // As a style sheet may write it: "380ms" or ".38s".
    const speed = getComputedStyle(node).getPropertyValue("--co-speed").trim();
    const time = (Number.parseFloat(speed) || 0) * (speed.endsWith("ms") ? 1 : 1000);
    const duration = prefersReducedMotion.current ? 0 : time;
    return {
      duration,
      easing: cubicOut,
      css: (share: number) =>
        `flex-grow: ${share}; margin-left: ${(share - 1) * gap}px; opacity: ${share}`,
    };
  }
</script>

{#snippet heading()}
  <h2 id="payment-checkout-title" class="co-title">
    {#if view === "caption"}
      <!-- Every line is as wide as its words: so is the soft patch behind it. -->
      {#each captionLines(title, wideCaption ? WIDE_CAPTION_LINE : undefined) as line, index (index)}{index
          ? " "
          : ""}<span class="co-title-line">{line}</span>{/each}
    {:else}{title}{/if}
  </h2>
{/snippet}

<div
  class={[
    "co-header",
    {
      "is-hero": view === "hero",
      "is-center": view === "center",
      "is-caption": view === "caption",
    },
  ]}
  data-view={view}
>
  <div class="co-header-row">
    {#if back}
      <button type="button" class="co-icon-button co-back" aria-label={t("wa_back")} onclick={back}>
        <ArrowLeft size={18} />
      </button>
    {/if}
    <div class="co-header-copy">
      {@render heading()}
      {#if stepCount > 1}
        <span class="co-subtitle">
          {t("wa_co_step_of", { step: stepIndex + 1, count: stepCount })}{stepName
            ? ` · ${stepName}`
            : ""}
        </span>
      {:else if subtitle}
        <span class="co-subtitle">{subtitle}</span>
      {:else if count && !(number && total)}
        <span class="co-subtitle">{t("wa_co_poster_count", count)}</span>
      {/if}
    </div>
    {#if view === "caption" && number}
      <span class="co-header-number" aria-hidden="true">{number}{total && `/${total}`}</span>
    {/if}
    {#if view === "caption" && onclose}
      <button
        type="button"
        class="co-icon-button co-close"
        aria-label={t("wa_close")}
        onclick={onclose}
      >
        <X size={18} />
      </button>
    {/if}
  </div>
  {#if stepCount > 1}
    <div class="co-progress" aria-hidden="true">
      {#each Array.from({ length: stepCount }, (_, index) => index) as index (index)}
        <span class={{ "is-done": index <= stepIndex }} transition:line></span>
      {/each}
    </div>
  {/if}
</div>
