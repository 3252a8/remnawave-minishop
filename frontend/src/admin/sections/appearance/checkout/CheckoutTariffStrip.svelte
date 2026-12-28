<script lang="ts">
  import { ChevronRight } from "$components/ui/icons.js";
  import type { TariffLook } from "$lib/admin/checkoutTariffLooks";
  import type { Translate } from "$lib/webapp/types";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
  import CheckoutTariffThumb from "./CheckoutTariffThumb.svelte";
  import { tariffPictureLabel, type CheckoutLabels } from "./checkoutLabels";

  // The tariffs as they look now, each leading to the one place where its picture,
  // colour and words are set.
  let {
    at,
    labels,
    looks,
    onopen,
  }: {
    at: Translate;
    labels: CheckoutLabels;
    looks: readonly TariffLook[];
    onopen: (key: string) => void;
  } = $props();
</script>

{#if looks.length}
  <BuilderSettingRow label={at("checkout_layout_section_looks")} wide>
    <div
      class="cb-strip"
      role="group"
      aria-label={at("checkout_layout_section_looks")}
      data-tariff-strip
    >
      {#each looks as look (look.key)}
        <button type="button" data-tariff-look={look.key} onclick={() => onopen(look.key)}>
          <CheckoutTariffThumb {look} />
          <span class="cb-strip-copy">
            <strong>{look.name}</strong>
            <small>{tariffPictureLabel(labels, look)}</small>
          </span>
          <ChevronRight size={16} aria-hidden="true" />
        </button>
      {/each}
    </div>
  </BuilderSettingRow>
{/if}

<style>
  .cb-strip {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(100%, 200px), 1fr));
    gap: 8px;
  }
  button {
    display: grid;
    grid-template-columns: 44px minmax(0, 1fr) 16px;
    align-items: center;
    gap: 12px;
    min-width: 0;
    min-height: 62px;
    padding: 8px 10px 8px 8px;
    border: 1px solid var(--admin-border);
    border-radius: 14px;
    background: var(--admin-surface);
    color: var(--admin-text);
    font: inherit;
    text-align: left;
    cursor: pointer;
    transition:
      border-color 140ms ease,
      background-color 140ms ease;
  }
  button:hover {
    border-color: var(--admin-border-strong);
    background: var(--admin-surface-2);
  }
  button:focus-visible {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: 2px;
  }
  button > :global(svg) {
    color: var(--admin-muted);
  }
  .cb-strip-copy {
    display: grid;
    gap: 1px;
    min-width: 0;
  }
  strong,
  small {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  strong {
    font-size: 14px;
    font-weight: 600;
  }
  small {
    color: var(--admin-muted);
    font-size: 12.5px;
  }
  /* Two in a row on a phone: the arrow gives its place to the name. */
  @container cb-mid (max-width: 560px) {
    .cb-strip {
      grid-template-columns: repeat(auto-fill, minmax(min(100%, 140px), 1fr));
    }
    button {
      grid-template-columns: 44px minmax(0, 1fr);
      gap: 9px;
      min-height: 58px;
      padding: 6px;
    }
    button > :global(svg) {
      display: none;
    }
    small {
      font-size: 12px;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    button {
      transition: none;
    }
  }
</style>
