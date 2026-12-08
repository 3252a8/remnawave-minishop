<script lang="ts">
  import Badge from "$components/ui/badge.svelte";

  type Props = {
    reward: string;
    fullWidth?: boolean;
    inline?: boolean;
    variant?: "default" | "success" | "warning";
  };
  let { reward, fullWidth = false, inline = false, variant = "default" }: Props = $props();
</script>

{#if reward}
  <div class="survey-reward" class:reward-full-width={fullWidth} class:reward-inline={inline}>
    <Badge wrap {variant}>{reward}</Badge>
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
  .reward-full-width,
  .reward-inline {
    margin-block-start: 0;
  }
  .reward-full-width :global([data-slot="badge"]) {
    width: 100%;
    padding: 8px 16px;
    border-radius: var(--radius);
  }
</style>
