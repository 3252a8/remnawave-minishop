<script lang="ts">
  import { ArrowRight, Link2 } from "$components/ui/icons.js";
  import { openArrival } from "$lib/webapp/arrival.svelte";
  import type { Translate } from "$lib/webapp/types.js";

  // An invitation that was put off: it is one tap away until it is taken or expires.
  let { t }: { t: Translate } = $props();
</script>

<button type="button" class="family-waiting" onclick={() => openArrival("family")}>
  <Link2 size={20} aria-hidden="true" />
  <span>
    <strong>{t("wa_family_incoming")}</strong>
    <small>{t("wa_family_waiting_hint")}</small>
  </span>
  <ArrowRight size={17} aria-hidden="true" />
</button>

<style>
  .family-waiting {
    display: flex;
    align-items: center;
    box-sizing: border-box;
    width: 100%;
    min-height: 58px;
    padding: 10px 14px;
    gap: 12px;
    border: 1px solid color-mix(in srgb, var(--accent) 45%, transparent);
    border-radius: var(--radius-card, 16px);
    background: var(--panel);
    color: inherit;
    cursor: pointer;
    font: inherit;
    text-align: left;
  }
  .family-waiting:focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }
  span {
    display: grid;
    flex: 1;
    min-width: 0;
    gap: 2px;
  }
  .family-waiting > :global(svg) {
    flex: none;
  }
  .family-waiting > :global(svg:first-child) {
    color: var(--accent);
  }
  small {
    color: var(--muted);
    font-size: 13px;
    line-height: 1.4;
  }
</style>
