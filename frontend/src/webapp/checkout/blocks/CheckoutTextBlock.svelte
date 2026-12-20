<script lang="ts">
  let { type, view = "", text = "" }: { type: string; view?: string; text?: string } = $props();
</script>

{#if type === "divider"}
  <div class={["co-divider", { "is-space": view === "space" }]} aria-hidden="true"></div>
{:else if text}
  <p class={["co-text", { "is-card": view === "card" }]}>{text}</p>
{/if}
