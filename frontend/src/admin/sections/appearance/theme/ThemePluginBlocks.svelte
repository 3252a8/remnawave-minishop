<script lang="ts">
  import { AdminButton } from "$components/patterns/admin/index.js";
  import {
    isMovable,
    pluginRows,
    withoutPlugin,
    withPluginHidden,
    type CabinetPluginBlock,
  } from "$lib/admin/themePluginBlocks";
  import type { ThemeBuilder } from "$lib/theme/builder";
  import type { PluginScreen } from "$lib/theme/pluginBlocks";
  import type { Translate } from "$lib/webapp/types";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";

  // «Plugins» under the blocks of a screen: those «Order» has no row for — standing inside
  // a card or in the place of the core's block, and those whose plugin is gone.
  let {
    at,
    builder,
    blocks,
    screen,
    onchange,
  }: {
    at: Translate;
    builder: ThemeBuilder;
    blocks: readonly CabinetPluginBlock[];
    screen: PluginScreen;
    onchange: (next: ThemeBuilder) => void;
  } = $props();

  const inOrder = $derived(blocks.filter(isMovable).map((item) => `${item.screen} ${item.block}`));
  const rows = $derived(
    pluginRows(builder, blocks, screen).filter((row) => !inOrder.includes(`${screen} ${row.block}`))
  );
</script>

{#if rows.length}
  <section class="cb-card" data-section="plugins">
    <h3>{at("theme_builder_plugins")}</h3>
    <div class="cb-card-body">
      <p class="cb-note">{at("theme_builder_plugins_hint")}</p>
    </div>
    {#each rows as { block, name, hidden, missing } (block)}
      {const action = $derived(
        at(`theme_builder_plugin_${missing ? "remove" : hidden ? "show" : "hide"}`)
      )}
      <BuilderSettingRow
        label={name}
        hint={at(`theme_builder_plugin_${missing ? "missing" : hidden ? "hidden" : "shown"}`)}
      >
        <AdminButton
          size="sm"
          data-plugin-block={block}
          aria-label={`${action} — ${name}`}
          onclick={() =>
            onchange(
              missing
                ? withoutPlugin(builder, screen, block)
                : withPluginHidden(builder, screen, block, !hidden)
            )}
        >
          {action}
        </AdminButton>
      </BuilderSettingRow>
    {/each}
  </section>
{/if}
