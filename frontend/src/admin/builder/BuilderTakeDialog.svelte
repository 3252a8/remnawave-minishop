<script lang="ts">
  import type { Snippet } from "svelte";
  import { Dialog } from "$components/ui/index.js";
  import BuilderOptionCards from "./BuilderOptionCards.svelte";
  import type { Option } from "./options";

  // "Take from…": the other entries of the library as cards with their pictures; a tap
  // takes the part being edited from the chosen one. Everything stays editable after.
  let {
    open,
    title,
    description,
    label,
    closeLabel,
    items,
    current,
    thumb,
    ontake,
    onclose,
  }: {
    open: boolean;
    title: string;
    /** What will change: one screen, one part of the style. */
    description: string;
    /** The name of the list for screen readers. */
    label: string;
    closeLabel: string;
    /** Every other entry of the library: built-in and own. */
    items: Option[];
    /** The entry the part already looks like; nothing is marked when none. */
    current: string;
    thumb: Snippet<[Option]>;
    ontake: (key: string) => void;
    onclose: () => void;
  } = $props();
</script>

<Dialog
  {open}
  portal
  class="admin-dialog cb-take-dialog"
  {title}
  {description}
  {closeLabel}
  {onclose}
>
  <BuilderOptionCards kind="source" {label} labelHidden value={current} {items} onchange={ontake}>
    {#snippet drawing(option)}
      {@render thumb(option)}
    {/snippet}
  </BuilderOptionCards>
</Dialog>
