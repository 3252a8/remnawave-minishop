<script lang="ts" generics="T extends string">
  import type { Snippet } from "svelte";
  import { Tabs } from "$components/ui/primitives.js";

  // The tabs every screen of the editor shares: «Order», the screen's
  // own ones, «Screen». The content of the chosen one is the section's own.
  let {
    tabs,
    label,
    nameOf,
    tab = $bindable(),
    children,
  }: {
    tabs: readonly T[];
    label: string;
    nameOf: (tab: T) => string;
    tab: T;
    children: Snippet<[T]>;
  } = $props();
</script>

<Tabs.Root class="cb-tabs" value={tab} onValueChange={(value: string) => (tab = value as T)}>
  <Tabs.List class="cb-tabs-list" aria-label={label}>
    {#each tabs as name (name)}
      <Tabs.Trigger class="cb-tabs-trigger" value={name} data-home-tab={name}
        >{nameOf(name)}</Tabs.Trigger
      >
    {/each}
  </Tabs.List>
  <Tabs.Content value={tab} class="cb-tab-body" tabindex={-1} data-tab={tab}>
    {@render children(tab)}
  </Tabs.Content>
</Tabs.Root>
