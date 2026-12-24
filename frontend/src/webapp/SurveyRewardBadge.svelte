<script lang="ts">
  import Badge from "$components/ui/badge.svelte";

  type Props = {
    reward: string;
    inline?: boolean;
    variant?: "default" | "success" | "warning";
  };
  let { reward, inline = false, variant = "default" }: Props = $props();
</script>

{#if reward}
  <div class={["survey-reward", { "reward-inline": inline }]}>
    <Badge wrap {variant}>{reward}</Badge>
  </div>
{/if}

<style>
  .survey-reward {
    margin-block-start: 6px;
    min-width: 0;
  }
  .survey-reward :global([data-slot="badge"]) {
    line-height: 1.3;
  }
  .reward-inline {
    margin-block-start: 0;
  }
</style>
