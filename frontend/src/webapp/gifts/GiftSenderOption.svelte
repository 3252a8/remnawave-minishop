<script lang="ts">
  import Checkbox from "$components/ui/checkbox.svelte";
  import type { Translate } from "$lib/webapp/types.js";

  // A gift is anonymous until its buyer allows the name, which is told here as it will be seen.
  let {
    checked = $bindable(false),
    name,
    t,
  }: { checked?: boolean; name: string; t: Translate } = $props();
</script>

<label class="gift-sender">
  <Checkbox bind:checked />
  <span>
    {t("wa_gift_show_sender")}
    <small>{t("wa_gift_show_sender_as", { name })}</small>
  </span>
</label>

<style>
  .gift-sender {
    display: flex;
    align-items: flex-start;
    min-width: 0;
    gap: 10px;
    font-size: 13px;
    font-weight: 600;
    line-height: 1.4;
    cursor: pointer;
  }
  /* The name stands beside the words where there is room, and under them on a phone. */
  .gift-sender > span {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    min-width: 0;
    gap: 2px 10px;
  }
  small {
    overflow: hidden;
    max-width: 100%;
    color: var(--muted);
    font-size: 12px;
    font-weight: 400;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
</style>
