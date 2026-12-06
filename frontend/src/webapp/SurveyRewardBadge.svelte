<script lang="ts">
  import Badge from "$components/ui/badge.svelte";

  type Props = { reward: string; fullWidth?: boolean };
  let { reward, fullWidth = false }: Props = $props();
</script>

{#if reward}
  <div class="survey-reward" class:reward-full-width={fullWidth}>
    <Badge wrap>{reward}</Badge>
  </div>
{/if}

<style>
  .survey-reward {
    margin-block-start: 4px;
    min-width: 0;
  }
  .survey-reward :global([data-slot="badge"]) {
    line-height: 1.4;
  }
  .reward-full-width {
    margin-block-start: 0;
  }
  .reward-full-width :global([data-slot="badge"]) {
    width: 100%;
    padding: 8px 16px;
    border-radius: var(--radius);
  }
</style>
