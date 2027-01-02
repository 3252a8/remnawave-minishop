<script lang="ts">
  import { familyColor } from "$lib/webapp/familyColors";

  // Every device of the subscription as one cell, in the colour of who has it.
  const MANY = 24;
  let {
    parts,
    label,
  }: { parts: readonly { name: string; count: number; index: number }[]; label: string } = $props();
  /** So many cells do not fit a phone: then a person is one stripe as long as their part. */
  const whole = $derived(parts.reduce((sum, part) => sum + part.count, 0) > MANY);
  const cells = $derived(
    parts.flatMap((part, order) =>
      Array.from({ length: whole ? 1 : Math.max(0, part.count) }, (_, cell) => ({
        key: `${order}-${cell}`,
        index: part.index,
        size: whole ? part.count : 1,
        /** The first device of the next person stands apart. */
        starts: order > 0 && cell === 0,
      }))
    )
  );
</script>

<div
  class={["family-bar", { whole }]}
  role="img"
  aria-label="{label}: {parts.map((part) => `${part.name} ${part.count}`).join(', ')}"
>
  {#each cells as cell (cell.key)}
    <i
      class={{ starts: cell.starts }}
      style:background={familyColor(cell.index)}
      style:flex-grow={cell.size}
    ></i>
  {/each}
</div>

<style>
  .family-bar {
    display: flex;
    gap: 3px;
  }
  i {
    flex: 1 1 0;
    min-width: 0;
    height: 12px;
    border-radius: 3px;
  }
  i.starts {
    margin-inline-start: 5px;
  }
  .whole {
    gap: 2px;
  }
  .whole i.starts {
    margin-inline-start: 0;
  }
</style>
