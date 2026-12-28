<script lang="ts">
  import type { Attachment } from "svelte/attachments";
  import { ChevronLeft, ChevronRight } from "$components/ui/icons.js";
  import type { Translate } from "$lib/webapp/types.js";
  import type { CheckoutTariffOption } from "../checkoutTariffs.js";
  import { leadLetters } from "../../parts/leadPrint.js";
  import { nameTrack } from "../nameTrack.js";
  import { wordsStyle } from "../../parts/posterMotion.js";
  import type { PosterPager } from "../../parts/posterPager.svelte.js";
  import { radioGroupKeys } from "../../parts/radioGroupKeys.js";
  import CheckoutMark from "../../parts/CheckoutMark.svelte";

  // The head of a plate where the names themselves are the choice: they turn in one
  // row, the chosen one in full size in the middle. Two arrows, a strip with a part
  // for every tariff and the finger turn them as well.
  let {
    tariffs,
    selectedIndex,
    pager,
    note,
    mark,
    t,
    onSelect,
  }: {
    tariffs: readonly CheckoutTariffOption[];
    selectedIndex: number;
    pager: PosterPager;
    note: (tariff: CheckoutTariffOption) => string;
    mark: (tariff: CheckoutTariffOption) => { label: string; corner: string };
    t: Translate;
    onSelect: (key: string) => void;
  } = $props();

  /** More parts than this would be dots: one line then has a runner. */
  const MOST_PARTS = 6;

  let widths = $state.raw<number[]>([]);
  /** The first place is taken at once, and only then names may travel. */
  let ready = $state(false);
  const places = $derived(nameTrack(widths, -pager.offset(0)));
  const last = $derived(tariffs.length - 1);
  const described = $derived(
    tariffs.some((tariff) => note(tariff) || mark(tariff).label || mark(tariff).corner)
  );

  const measure: Attachment<HTMLElement> = (row) => {
    const read = () => {
      const now = [...row.children].map((name) => (name as HTMLElement).offsetWidth);
      if (now.join() !== widths.join()) widths = now;
    };
    const observer = new ResizeObserver(read);
    for (const name of row.children) observer.observe(name);
    read();
    const frame = requestAnimationFrame(() => (ready = true));
    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame);
    };
  };

  function nameStyle(index: number): string {
    const place = places[index];
    if (!place) return "";
    const { x, scale, away } = place;
    return `transform: translate3d(${x.toFixed(1)}px, 0, 0) scale(${scale.toFixed(4)}); opacity: ${(1 - away * 0.45).toFixed(3)}`;
  }

  function turn(delta: number) {
    const tariff = tariffs[selectedIndex + delta];
    if (tariff) onSelect(tariff.key);
  }

  function pick(event: MouseEvent) {
    const { left, width } = (event.currentTarget as HTMLElement).getBoundingClientRect();
    const part = Math.floor(((event.clientX - left) / width) * tariffs.length);
    const tariff = tariffs[Math.max(0, Math.min(last, part))];
    if (tariff) onSelect(tariff.key);
  }
</script>

<div class={["co-turner", { "is-ready": ready }]}>
  <button
    type="button"
    class="co-turner-arrow"
    aria-label={t("wa_co_previous_tariff")}
    aria-disabled={selectedIndex === 0}
    onclick={() => turn(-1)}><ChevronLeft size={24} /></button
  >
  {#key tariffs.map((tariff) => tariff.key).join()}
    <div
      class="co-turner-names"
      role="radiogroup"
      aria-label={t("wa_co_tariff_choice")}
      data-ends
      {@attach radioGroupKeys}
      {@attach measure}
    >
      {#each tariffs as tariff, index (tariff.key)}
        <button
          type="button"
          role="radio"
          aria-checked={index === selectedIndex}
          class="co-lead-title"
          style={`--co-chars: ${leadLetters(tariff.title)}; ${nameStyle(index)}`}
          onclick={() => onSelect(tariff.key)}>{tariff.title}</button
        >
      {/each}
    </div>
  {/key}
  <button
    type="button"
    class="co-turner-arrow"
    aria-label={t("wa_co_next_tariff")}
    aria-disabled={selectedIndex === last}
    onclick={() => turn(1)}><ChevronRight size={24} /></button
  >
</div>
{#if described}
  <div class="co-turner-notes">
    {#each tariffs as tariff, index (tariff.key)}
      <div
        class="co-poster-page"
        aria-hidden={index === selectedIndex ? undefined : "true"}
        style={wordsStyle(pager.offset(index), pager.motion)}
      >
        <CheckoutMark {...mark(tariff)} />
        {#if note(tariff)}<p>{note(tariff)}</p>{/if}
      </div>
    {/each}
  </div>
{/if}
<!-- The same choice for a finger: the names are there for everybody else. -->
<button
  type="button"
  class={["co-turner-parts", { "is-line": tariffs.length > MOST_PARTS }]}
  tabindex="-1"
  aria-hidden="true"
  style:--co-parts={tariffs.length}
  style:--co-part={selectedIndex}
  onclick={pick}
>
  {#if tariffs.length > MOST_PARTS}<i class="is-active"></i>
  {:else}{#each tariffs as tariff, index (tariff.key)}<i
        class={{ "is-active": index === selectedIndex }}
      ></i>{/each}{/if}
</button>
