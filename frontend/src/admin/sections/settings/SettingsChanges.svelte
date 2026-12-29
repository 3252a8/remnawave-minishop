<script lang="ts">
  import { Undo2 } from "$components/ui/icons.js";
  import { Popover } from "$components/ui/primitives.js";
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { getSettingsPage } from "./settingsPage.svelte";

  // What is changed and not saved, over every screen: one press leads to the setting, another
  // takes the change back.
  let { onjump }: { onjump: (key: string) => void } = $props();

  const page = getSettingsPage();
  const { tools } = page;
  const at = $derived(tools.at);
  let open = $state(false);
  const keys = $derived(Object.keys(tools.store.settingsDirty));
  const extra = $derived(Number(tools.store.extraDirtyCount || 0));
  const count = $derived(keys.length + extra);
  const label = $derived(at("settings_changed_count", { count }));

  function name(key: string): string {
    const field = tools.field(key);
    return field ? tools.label(field) : key;
  }
</script>

{#if count}
  <Popover.Root bind:open>
    <Popover.Trigger class="admin-btn admin-btn-md settings-changes-trigger" data-settings-changes
      >{label}</Popover.Trigger
    >
    <Popover.Portal>
      <Popover.Content
        class="settings-popover"
        side="bottom"
        align="end"
        sideOffset={8}
        aria-label={label}
      >
        <ul>
          {#each keys as key (key)}
            <li>
              <button
                type="button"
                onclick={() => {
                  open = false;
                  onjump(key);
                }}><strong>{name(key)}</strong><small>{page.pathOf(key)}</small></button
              >
              <AdminButton
                size="sm"
                variant="ghost"
                aria-label={at("settings_undo_named", { name: name(key) })}
                title={at("settings_undo")}
                onclick={() => tools.store.clearDirty(key)}><Undo2 size={14} /></AdminButton
              >
            </li>
          {/each}
          {#if extra}<li><p>{at("settings_changed_elsewhere", { count: extra })}</p></li>{/if}
        </ul>
      </Popover.Content>
    </Popover.Portal>
  </Popover.Root>
{/if}
