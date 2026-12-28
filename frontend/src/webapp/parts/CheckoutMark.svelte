<script lang="ts">
  // What the owner wrote on a tariff: its caption ("Popular") and its sign of one or
  // two letters, in the small print beside a name.
  let { label = "", corner = "" }: { label?: string; corner?: string } = $props();
</script>

{#if label || corner}
  <span class="co-lead-tag co-mark"
    >{#if corner}<i aria-hidden="true">{corner}</i>{/if}{label}</span
  >
{/if}
