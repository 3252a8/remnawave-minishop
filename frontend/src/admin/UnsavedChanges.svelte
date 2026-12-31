<script lang="ts">
  import { ChevronDown, Undo2 } from "$components/ui/icons.js";
  import { Popover } from "$components/ui/primitives.js";
  import { AdminButton } from "$components/patterns/admin/index.js";
  import type { Translate } from "$lib/webapp/types";
  import "./changesPopover.css";

  // What is changed and not saved, beside the Save: one press leads to the change, another
  // takes it back. The settings and the translations show the same list.
  type Change = {
    id: string;
    name: string;
    /** Where it stands or what it is now. */
    detail: string;
  };
  type Props = {
    at: Translate;
    items: readonly Change[];
    /** Changes an editor keeps to itself: they are counted, and undone only all together. */
    extra?: number;
    onopen: (id: string) => void;
    onundo: (id: string) => void;
    onundoall: () => void;
  };
  let { at, items, extra = 0, onopen, onundo, onundoall }: Props = $props();

  let open = $state(false);
  const count = $derived(items.length + extra);
  const label = $derived(at("settings_changed_count", { count }));
</script>

{#if count}
  <Popover.Root bind:open>
    <Popover.Trigger class="admin-btn admin-btn-md settings-changes-trigger" data-settings-changes
      ><span>{label}</span><ChevronDown size={14} aria-hidden="true" /></Popover.Trigger
    >
    <Popover.Portal>
      <Popover.Content
        class="settings-popover"
        side="bottom"
        align="end"
        sideOffset={8}
        collisionPadding={12}
        aria-label={label}
      >
        <ul>
          {#each items as item (item.id)}
            <li>
              <button
                type="button"
                onclick={() => {
                  open = false;
                  onopen(item.id);
                }}><strong>{item.name}</strong><small>{item.detail}</small></button
              >
              <AdminButton
                size="sm"
                variant="ghost"
                aria-label={at("settings_undo_named", { name: item.name })}
                title={at("settings_undo")}
                onclick={() => onundo(item.id)}><Undo2 size={14} /></AdminButton
              >
            </li>
          {/each}
          {#if extra}<li><p>{at("settings_changed_elsewhere", { count: extra })}</p></li>{/if}
        </ul>
        {#if count > 1}
          <div class="settings-popover-foot">
            <AdminButton
              size="sm"
              variant="ghost"
              data-undo-all
              onclick={() => {
                open = false;
                onundoall();
              }}><Undo2 size={14} aria-hidden="true" />{at("settings_undo_all")}</AdminButton
            >
          </div>
        {/if}
      </Popover.Content>
    </Popover.Portal>
  </Popover.Root>
{/if}
