<script lang="ts">
  import { AdminButton } from "$components/patterns/admin/index.js";
  import type { Translate } from "$lib/webapp/types";

  // An open row of «Order» whose block is not on the screen: why, in one line, instead of
  // settings nothing would show of; a hidden block comes back from here.
  let {
    at,
    text,
    onshow,
  }: {
    at: Translate;
    text: string;
    onshow?: () => void;
  } = $props();
</script>

<div class="theme-block-off" data-block-off>
  <p class="cb-note">{text}</p>
  {#if onshow}
    <AdminButton size="sm" data-block-show onclick={onshow}
      >{at("theme_builder_plugin_show")}</AdminButton
    >
  {/if}
</div>

<style>
  .theme-block-off {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px 12px;
  }
</style>
