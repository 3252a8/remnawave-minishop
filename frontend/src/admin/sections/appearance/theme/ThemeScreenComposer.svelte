<script lang="ts">
  import ThemeOutlineRow from "./ThemeOutlineRow.svelte";
  import ThemePictureRow from "./ThemePictureRow.svelte";
  import { onDestroy, type Snippet } from "svelte";
  import { Undo2 } from "$components/ui/icons.js";
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { withPluginHidden, type CabinetPluginBlock } from "$lib/admin/themePluginBlocks";
  import {
    movablePlugins,
    orderRows,
    placeOf,
    pluginItem,
    returnedRow,
  } from "$lib/admin/themePluginOrder";
  import {
    drawnOnPhone,
    rowWidths,
    withBlockWidth,
    widthSummary,
    type DeviceWidth,
  } from "$lib/admin/themeBlockWidths";
  import { isPluginBlock } from "$lib/theme/pluginBlocks";
  import {
    changedScreenBlock,
    hasScreenDesktop,
    movedScreenBlock,
    screenAlignOf,
    screenBlocksOf,
    toggledScreenBlock,
    withScreenAlign,
    withScreenBlocks,
    withScreenDesktop,
    withScreenPreset,
    type ScreenList,
  } from "$lib/admin/themeScreenEditor";
  import {
    hintKey,
    screenBlockKey,
    screenPresetKey,
    screenVariantKey,
  } from "$lib/admin/themeBlockKeys";
  import { SCREEN_PRESETS } from "$lib/admin/themeScreenPresets";
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import type { BuilderScreenBlock, ThemeBuilder } from "$lib/theme/builder";
  import { SCREEN_ALIGNS, type BlockWidth, type ScreenAlign } from "$lib/theme/composition";
  import {
    SCREEN_REGISTRIES,
    screenVariants,
    type ComposedScreen,
  } from "$lib/theme/screensComposition";
  import type { Translate } from "$lib/webapp/types";
  import BuilderDrawing from "../../../builder/BuilderDrawing.svelte";
  import BuilderOptionCards from "../../../builder/BuilderOptionCards.svelte";
  import BuilderOrderList, {
    type BuilderOrderItem,
    type BuilderOrderLabels,
  } from "../../../builder/BuilderOrderList.svelte";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
  import { ALIGN_DRAWINGS } from "./homeDrawings";
  import { PRESET_DRAWINGS, SCREEN_VARIANT_DRAWINGS } from "./screenDrawings";
  import { drawnBlocks, screenFull } from "$lib/admin/themeDrawnBlocks.svelte";
  import { showOpenRow } from "$lib/admin/themeOpenRow.svelte";
  import { rowPartner } from "$lib/admin/themeRowPartner";
  import ThemeBlockOff from "./ThemeBlockOff.svelte";
  import ThemeWidthRows from "./ThemeWidthRows.svelte";
  import ThemeComposerTabs from "./ThemeComposerTabs.svelte";
  import ThemeScreenSpacing from "./ThemeScreenSpacing.svelte";

  // A screen of the cabinet in the editor: the tabs «Order» and «Screen» the home
  // screen shares. «Order»: «Start from a layout» — the screen's starting layouts — and the
  // list of blocks as on the home screen, a row opening to the block's view and width; a
  // computer's own list. «Screen»: where the blocks stand and the spacing. The section
  // adds its own settings by `panel` (under a block's view) and `options`.
  let {
    at,
    builder,
    screen,
    plugins = [],
    pictures,
    panel,
    options,
    off = () => "",
    onchange,
    ondevice,
  }: {
    at: Translate;
    builder: ThemeBuilder;
    screen: ComposedScreen;
    /** The blocks of plugins on the cabinet's screens: rows of «Order» too. */
    plugins?: readonly CabinetPluginBlock[];
    /** The shop's media library, for the pictures of the blocks. */
    pictures: CheckoutPictures;
    /** A section's own settings of a block, under its view. */
    panel?: Snippet<[string, ScreenList]>;
    /** A section's own settings of the whole screen, under the list. */
    options?: Snippet;
    /** Why a block that is not hidden is still not on the screen by itself; "" when it is. */
    off?: (type: string, list: ScreenList) => string;
    onchange: (next: ThemeBuilder) => void;
    /** The preview turns to the device a setting is of. */
    ondevice?: (device: "phone" | "desktop") => void;
  } = $props();

  type Tab = "order" | "screen";
  let tab = $state<Tab>("order");
  let open = $state<string | null>(null);
  let openDesktop = $state<string | null>(null);
  /** The list the owner touched last: the preview shows its open row. */
  let touched = $state<ScreenList>("phone");

  const registry = $derived(SCREEN_REGISTRIES[screen]);
  const phone = $derived(screenBlocksOf(builder, screen));
  const desktopOn = $derived(hasScreenDesktop(builder, screen));
  const desktop = $derived(desktopOn ? screenBlocksOf(builder, screen, "desktop") : []);
  /** What the phone's list draws there, for its rows and the choice of a width. */
  const onPhone = $derived(drawnOnPhone(phone));
  const widthsOf = (list: "phone" | "desktop", block: { type: string; width?: BlockWidth }) => {
    const blocks: (typeof block)[] = list === "desktop" ? desktop : phone;
    return rowWidths(placeOf(block, blocks, movable), onPhone, list, desktopOn);
  };
  const own = $derived(screen === "bonuses" ? "invite" : screen);
  const movable = $derived(movablePlugins(plugins, own));
  const change = (list: ScreenList, next: Parameters<typeof withScreenBlocks>[3]) =>
    onchange(withScreenBlocks(builder, screen, list, next));
  /** A list of its own device is looked at on that device. */
  function touch(list: ScreenList) {
    touched = list;
    if (desktopOn) ondevice?.(list);
  }
  function toggle(list: ScreenList, type: string, hidden = false) {
    touch(list);
    if (isPluginBlock(type)) onchange(withPluginHidden(builder, own, type, !hidden));
    else onchange(toggledScreenBlock(builder, screen, type, list));
  }
  const widen = (list: ScreenList, type: string, choice: DeviceWidth) =>
    change(list, (blocks) => withBlockWidth(blocks, type, choice, { list, plugins: movable }));
  /** What may stand in the empty place beside a block of the list. */
  function partnerOf(list: ScreenList, type: string, device: "phone" | "desktop") {
    const blocks = orderRows(list === "desktop" ? desktop : phone, movable);
    return rowPartner(blocks, type, device, {
      onPhone,
      drawn: drawnBlocks(),
      whole: device === "phone" ? registry.wideOnPhone : [],
    });
  }
  const partnerName = (list: ScreenList, type: string, device: "phone" | "desktop") => {
    const partner = partnerOf(list, type, device);
    return partner ? items[list].find((item) => item.key === partner.type)?.name : undefined;
  };
  function move(list: ScreenList, from: number, to: number) {
    touch(list);
    onchange(movedScreenBlock(builder, screen, from, to, list, movable));
  }
  const presets = $derived(SCREEN_PRESETS[screen]);
  // A starting layout is one step: «Undo» brings back the screen as it was, until the
  // owner changes anything else.
  let undo = $state.raw<{ id: string; before: ThemeBuilder; after: ThemeBuilder } | null>(null);
  const undoable = $derived(undo !== null && undo.after === builder ? undo : null);
  function applyPreset(id: string) {
    const preset = presets.find((item) => item.id === id);
    if (!preset) return;
    const next = withScreenPreset(builder, screen, preset);
    undo = { id, before: builder, after: next };
    onchange(next);
  }

  const labels: BuilderOrderLabels = $derived({
    drag: (block) => at("theme_builder_home_block_drag", { block }),
    up: (block) => at("theme_builder_home_block_up", { block }),
    down: (block) => at("theme_builder_home_block_down", { block }),
    hide: (block) => at("theme_builder_home_block_hide", { block }),
    show: (block) => at("theme_builder_home_block_show", { block }),
    pinned: at("theme_builder_screen_block_pinned"),
    moved: (block, place, total) => at("checkout_layout_moved", { block, place, total }),
    expand: (block) => at("theme_builder_home_block_expand", { block }),
  });

  const blockName = (type: string) => at(screenBlockKey(screen, type));
  const variantName = (type: string, variant: string) =>
    at(screenVariantKey(screen, type, variant));
  function summary(list: "phone" | "desktop", block: BuilderScreenBlock) {
    const { type, variant, picture } = block;
    const variants = screenVariants(screen, type);
    const parts: string[] = [];
    if (variants.length > 1) parts.push(variantName(type, variant ?? variants[0]));
    parts.push(widthSummary(at, widthsOf(list, block)));
    if (picture) parts.push(at("theme_builder_picture_has"));
    return parts.join(" · ");
  }
  function itemsOf(list: ScreenList): BuilderOrderItem[] {
    const blocks = list === "desktop" ? desktop : phone;
    return orderRows(blocks, movable).map((block) => {
      const { type, hidden } = block;
      const plugin = movable.find((item) => item.block === type);
      if (plugin)
        return pluginItem(
          at,
          builder,
          plugin,
          widthSummary(at, widthsOf(list, block)),
          blocks,
          blockName
        );
      return {
        key: type,
        name: blockName(type),
        note: hidden
          ? at("theme_builder_home_block_hidden")
          : off(type, list) || summary(list, block),
        hidden: Boolean(hidden),
        hideable: !(registry.pinned as readonly string[]).includes(type),
        expandable: true,
      };
    });
  }
  const items = $derived({
    phone: itemsOf("phone"),
    desktop: desktopOn ? itemsOf("desktop") : [],
  });
  /** Why an open row has no settings: nothing on the screen would show them. */
  function offText(list: ScreenList, item: BuilderOrderItem): string {
    if (item.dim) return item.note ?? "";
    return item.hidden ? at("theme_builder_block_off") : off(item.key, list);
  }
  $effect(() => {
    const list = desktopOn ? touched : "phone";
    const key = list === "desktop" ? openDesktop : open;
    showOpenRow(items[list], tab === "order" ? key : null, (type) =>
      items[list].some((item) => item.key === type && offText(list, item) !== "")
    );
  });
  onDestroy(() => showOpenRow());
  function expand(list: ScreenList, key: string) {
    touch(list);
    if (list === "desktop") openDesktop = openDesktop === key ? null : key;
    else open = open === key ? null : key;
  }
</script>

{#snippet blockPanel(list: ScreenList, item: BuilderOrderItem)}
  {const text = $derived(offText(list, item))}
  {#if text}
    <ThemeBlockOff
      {at}
      {text}
      onshow={item.hidden ? () => toggle(list, item.key, true) : undefined}
    />
  {:else}
    {@render settings(list, item)}
  {/if}
{/snippet}
{#snippet settings(list: ScreenList, item: BuilderOrderItem)}
  {const type = $derived(item.key)}
  {const block = $derived(
    (list === "desktop" ? desktop : phone).find((entry) => entry.type === type)
  )}
  {const variants = $derived(screenVariants(screen, type))}
  {#if variants.length > 1}
    <BuilderOptionCards
      kind="variant"
      label={at("theme_builder_home_variant")}
      value={block?.variant ?? variants[0]}
      items={variants.map((value) => ({
        value,
        label: variantName(type, value),
        hint: at(hintKey(screenVariantKey(screen, type, value))),
      }))}
      onchange={(value) =>
        onchange(changedScreenBlock(builder, screen, type, { variant: value }, list))}
    >
      {#snippet drawing(option, pressed)}
        <BuilderDrawing
          shapes={SCREEN_VARIANT_DRAWINGS[`${screen}.${type}.${option.value}`] || []}
          active={pressed}
        />
      {/snippet}
    </BuilderOptionCards>
  {/if}
  {@render panel?.(type, list)}
  <ThemeWidthRows
    {at}
    widths={widthsOf(list, block ?? { type })}
    note={list === "phone" && (registry.wideOnPhone as readonly string[]).includes(type)
      ? at("theme_builder_width_phone_whole")
      : ""}
    partners={{
      phone: partnerName(list, type, "phone"),
      desktop: partnerName(list, type, "desktop"),
    }}
    onpartner={(device) => {
      const partner = partnerOf(list, type, device);
      if (partner) widen(list, partner.type, partner.choice);
    }}
    onchange={(choice) => widen(list, type, choice)}
    {ondevice}
  />
  {#if !(registry.unoutlined as readonly string[] | undefined)?.includes(type)}
    <ThemeOutlineRow
      {at}
      value={block?.outline}
      onchange={(outline) =>
        onchange(changedScreenBlock(builder, screen, type, { outline }, list, movable))}
    />
    <ThemePictureRow
      {at}
      block={item.name}
      value={block?.picture}
      {pictures}
      onchange={(picture) =>
        onchange(changedScreenBlock(builder, screen, type, { picture }, list, movable))}
    />
  {/if}
  {#if isPluginBlock(type) && block && !block.kept}
    <AdminButton
      size="sm"
      data-plugin-return={type}
      onclick={() => change(list, (blocks) => returnedRow(blocks, movable, type))}
      >{at("theme_builder_plugin_return")}</AdminButton
    >
  {/if}
{/snippet}
{#snippet phonePanel(item: BuilderOrderItem)}{@render blockPanel("phone", item)}{/snippet}
{#snippet desktopPanel(item: BuilderOrderItem)}{@render blockPanel("desktop", item)}{/snippet}

<ThemeComposerTabs
  tabs={["order", "screen"] as const}
  label={at("theme_builder_screen_tabs")}
  nameOf={(name) => at(`theme_builder_home_tab_${name}`)}
  bind:tab
>
  {#snippet children(current: Tab)}
    {#if current === "order"}
      <section class="cb-card" data-section="screen-presets">
        <h3>{at("theme_builder_screen_presets")}</h3>
        <div class="cb-card-body">
          <p class="cb-note">{at("theme_builder_screen_presets_hint")}</p>
          <BuilderOptionCards
            kind="preset"
            label={at("theme_builder_screen_presets")}
            labelHidden
            value=""
            items={presets.map((preset) => ({
              value: preset.id,
              label: at(screenPresetKey(screen, preset.id)),
              hint: at(hintKey(screenPresetKey(screen, preset.id))),
            }))}
            onchange={applyPreset}
          >
            {#snippet drawing(item, pressed)}
              <BuilderDrawing
                shapes={PRESET_DRAWINGS[`${screen}.${item.value}`] || []}
                active={pressed}
              />
            {/snippet}
          </BuilderOptionCards>
          {#if undoable}
            <p class="cb-change" data-preset-applied={undoable.id}>
              <span
                >{at("theme_builder_screen_preset_applied", {
                  name: at(screenPresetKey(screen, undoable.id)),
                })}</span
              >
              <button
                type="button"
                data-preset-undo
                onclick={() => {
                  const before = undoable.before;
                  undo = null;
                  onchange(before);
                }}
                ><Undo2 size={15} aria-hidden="true" />{at(
                  "theme_builder_screen_preset_undo"
                )}</button
              >
            </p>
          {/if}
        </div>
      </section>

      <section class="cb-card" data-section="screen-order">
        <!-- Without a computer's own list the phone's stands on both. -->
        <h3>
          {desktopOn ? at("theme_builder_screen_order") : at("theme_builder_home_order_shared")}
        </h3>
        <div class="cb-card-body">
          <BuilderOrderList
            label={at("theme_builder_screen_order")}
            items={items.phone}
            {labels}
            expanded={open}
            panel={phonePanel}
            onmove={(from, to) => move("phone", from, to)}
            ontoggle={(type, hidden) => toggle("phone", type, hidden)}
            onexpand={(key) => expand("phone", key)}
          />
        </div>
        <BuilderSettingRow
          label={at("theme_builder_home_desktop")}
          hint={at("theme_builder_screen_desktop_hint")}
          checked={desktopOn}
          onchange={(on) => {
            onchange(withScreenDesktop(builder, screen, on));
            if (on) ondevice?.("desktop");
          }}
        />
        {#if desktopOn}
          <div class="cb-card-body" data-section="screen-order-desktop">
            <BuilderOrderList
              label={at("theme_builder_home_order_desktop")}
              items={items.desktop}
              {labels}
              expanded={openDesktop}
              panel={desktopPanel}
              onmove={(from, to) => move("desktop", from, to)}
              ontoggle={(type, hidden) => toggle("desktop", type, hidden)}
              onexpand={(key) => expand("desktop", key)}
            />
          </div>
        {/if}
      </section>
      {@render options?.()}
    {:else}
      <section class="cb-card" data-section="screen-align">
        <h3>{at("theme_builder_home_align")}</h3>
        <div class="cb-card-body">
          <BuilderOptionCards
            kind="align"
            label={at("theme_builder_home_align")}
            labelHidden
            value={screenAlignOf(builder, screen)}
            items={SCREEN_ALIGNS.map((value) => ({
              value,
              label: at(`theme_builder_home_align_${value}`),
              hint: at(`theme_builder_screen_align_${value}_hint`),
            }))}
            onchange={(value) => onchange(withScreenAlign(builder, screen, value as ScreenAlign))}
          >
            {#snippet drawing(item, pressed)}
              <BuilderDrawing shapes={ALIGN_DRAWINGS[item.value]} active={pressed} />
            {/snippet}
          </BuilderOptionCards>
          {#if screenFull()}
            <p class="cb-note" role="status" data-align-full>{at("theme_builder_align_full")}</p>
          {/if}
        </div>
      </section>
      <ThemeScreenSpacing
        {at}
        {builder}
        {screen}
        section="screen-spacing"
        hints="theme_builder_screen_spacing"
        {onchange}
        {ondevice}
      />
    {/if}
  {/snippet}
</ThemeComposerTabs>
