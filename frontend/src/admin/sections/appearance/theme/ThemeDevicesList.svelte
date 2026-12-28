<script lang="ts">
  import {
    deviceFieldRows,
    movedField,
    toggledAction,
    toggledField,
    writtenFields,
  } from "$lib/admin/themeDevicesEditor";
  import {
    DEVICE_ACTIONS,
    FREE_PLACES,
    type BuilderDevicesParams,
    type DeviceField,
  } from "$lib/theme/devicesParams";
  import type { DevicesListView } from "$lib/webapp/deviceFields";
  import type { Translate } from "$lib/webapp/types";
  import BuilderOrderList, {
    type BuilderOrderItem,
    type BuilderOrderLabels,
  } from "../../../builder/BuilderOrderList.svelte";
  import BuilderSegmented from "../../../builder/BuilderSegmented.svelte";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";

  // «Devices» of «Devices»: the free places of the shelf, what a device shows — moved and
  // hidden as the blocks of the screen — its icon and the actions a card or a row keeps.
  let {
    at,
    params,
    view,
    onchange,
  }: {
    at: Translate;
    params: BuilderDevicesParams;
    view: DevicesListView;
    onchange: (path: string, value: unknown) => void;
  } = $props();

  const NAME = "theme_builder_devices";
  const rows = $derived(deviceFieldRows(params, view));
  const cards = $derived(view === "cards");
  /** Fields a device seldom has, or that the demo's name does not explain. */
  const NOTED: readonly DeviceField[] = ["model", "type"];
  const items = $derived(
    rows.map((row): BuilderOrderItem => ({
      key: row.type,
      name: at(`${NAME}_field_${row.type}`),
      note: row.hidden
        ? at("theme_builder_home_block_hidden")
        : NOTED.includes(row.type)
          ? at(`${NAME}_field_${row.type}_hint`)
          : "",
      hidden: Boolean(row.hidden),
      hideable: true,
    }))
  );
  const labels: BuilderOrderLabels = $derived({
    drag: (block) => at(`${NAME}_field_drag`, { block }),
    up: (block) => at(`${NAME}_field_up`, { block }),
    down: (block) => at(`${NAME}_field_down`, { block }),
    hide: (block) => at(`${NAME}_field_hide`, { block }),
    show: (block) => at(`${NAME}_field_show`, { block }),
    pinned: "",
    moved: (block, place, total) => at("checkout_layout_moved", { block, place, total }),
  });
</script>

{#if view === "shelf"}
  <BuilderSettingRow label={at(`${NAME}_free`)} hint={at(`${NAME}_free_hint`)}>
    <BuilderSegmented
      label={at(`${NAME}_free`)}
      labelHidden
      value={params.free ?? "one"}
      items={FREE_PLACES.map((value) => ({ value, label: at(`${NAME}_free_${value}`) }))}
      onchange={(value) => onchange("free", value === "one" ? undefined : value)}
    />
  </BuilderSettingRow>
{/if}
<div class="theme-device-fields" data-device-fields>
  <span class="theme-device-fields-name">{at(`${NAME}_fields`)}</span>
  <BuilderOrderList
    label={at(`${NAME}_fields`)}
    {items}
    {labels}
    onmove={(from, to) => onchange("fields", writtenFields(movedField(rows, from, to), view))}
    ontoggle={(type) =>
      onchange("fields", writtenFields(toggledField(rows, type as DeviceField), view))}
  />
  <p class="cb-note">
    {at(`${NAME}_fields_note`)}{#if cards}. {at(`${NAME}_fields_note_card`)}{/if}
  </p>
</div>
{#if view === "focus"}
  <p class="cb-note" data-icon-off>{at(`${NAME}_focus_note`)}</p>
{:else}
  <BuilderSettingRow
    label={at(`${NAME}_icon`)}
    checked={params.icon !== false}
    onchange={(on) => onchange("icon", on ? undefined : false)}
  />
{/if}
{#if cards || view === "list"}
  {#each DEVICE_ACTIONS as action (action)}
    <BuilderSettingRow
      label={at(`${NAME}_action_${action}`)}
      hint={at(cards ? `${NAME}_action_hint` : `${NAME}_action_hint_list`)}
      checked={params.actions?.includes(action) ?? true}
      onchange={(on) => onchange("actions", toggledAction(params, action, on))}
    />
  {/each}
{/if}

<style>
  .theme-device-fields {
    display: grid;
    gap: 8px;
    min-width: 0;
  }
  .theme-device-fields-name {
    color: var(--admin-text);
    font-size: 13px;
    font-weight: 600;
  }
</style>
