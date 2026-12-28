<script lang="ts">
  import { onDestroy, untrack } from "svelte";
  import ThemeOutlineRow from "./ThemeOutlineRow.svelte";
  import ThemePictureRow from "./ThemePictureRow.svelte";
  import { homeBlockKey, homeVariantKey } from "$lib/admin/themeBlockKeys";
  import { homeTab } from "$lib/admin/themeHomeTab.svelte";
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import {
    compactHid,
    compactHome,
    compactStandsAlone,
    copyCompactHome,
    withSubscriptionView,
  } from "$lib/admin/themeCompactHome";
  import {
    changedBlock,
    hasDesktop,
    homeBlocksOf,
    movedBlock,
    toggledBlock,
    withDesktop,
    withHomeBlocks,
    type HomeList,
  } from "$lib/admin/themeHomeEditor";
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
    type RowWidths,
    withBlockWidth,
    widthSummary,
    type DeviceWidth,
  } from "$lib/admin/themeBlockWidths";
  import { drawnBlocks } from "$lib/admin/themeDrawnBlocks.svelte";
  import { showOpenRow } from "$lib/admin/themeOpenRow.svelte";
  import { rowPartner } from "$lib/admin/themeRowPartner";
  import { devicesOf, devicesWithoutMenu, type Device } from "$lib/admin/themeSectionsRow";
  import { isPluginBlock } from "$lib/theme/pluginBlocks";
  import { AdminButton } from "$components/patterns/admin/index.js";
  import { keyValue, setKey } from "$lib/builder/edits";
  import {
    BUILDER_HOME_SUBSCRIPTION_PARTS,
    type PartVisibility,
    type ThemeBuilder,
  } from "$lib/theme/builder";
  import type { BlockWidth } from "$lib/theme/composition";
  import {
    HOME_REGISTRY,
    homeVariants,
    type HomeCompositionBlock,
  } from "$lib/theme/homeComposition";
  import type { HomeBlock } from "$lib/webapp/homeLayout";
  import type { Translate } from "$lib/webapp/types";
  import BuilderDrawing from "../../../builder/BuilderDrawing.svelte";
  import BuilderOptionCards from "../../../builder/BuilderOptionCards.svelte";
  import BuilderOrderList, {
    type BuilderOrderItem,
    type BuilderOrderLabels,
  } from "../../../builder/BuilderOrderList.svelte";
  import BuilderSegmented from "../../../builder/BuilderSegmented.svelte";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
  import ThemeBlockOff from "./ThemeBlockOff.svelte";
  import ThemeWidthRows from "./ThemeWidthRows.svelte";
  import ThemeComposerTabs from "./ThemeComposerTabs.svelte";
  import ThemeHeroCard from "./ThemeHeroCard.svelte";
  import ThemeHomeButtons from "./ThemeHomeButtons.svelte";
  import ThemeHomeScreen from "./ThemeHomeScreen.svelte";
  import ThemeLogoCard from "./ThemeLogoCard.svelte";
  import { VARIANT_DRAWINGS } from "./homeDrawings";

  // «Home»: the order of the blocks as in the template editor — the
  // handle, the name and a grey summary, the eye, a row that opens to the block's view
  // and width — with the menu pinned at the bottom; the group of buttons; the place of
  // the blocks on the screen and the spacing. The blocks of plugins are rows too.
  let {
    at,
    builder,
    baseLooks = {},
    plugins = [],
    pictures,
    start = null,
    onchange,
    ondevice,
  }: {
    at: Translate;
    builder: ThemeBuilder;
    baseLooks?: Record<string, string>;
    plugins?: readonly CabinetPluginBlock[];
    /** The shop's media library, for the hero's own pictures. */
    pictures: CheckoutPictures;
    /** The block whose row is open from the start. */
    start?: HomeBlock | null;
    /** `words`: what the step did besides the setting; it can be undone at once. */
    onchange: (next: ThemeBuilder, words?: string) => void;
    /** The preview turns to the device a setting is of. */
    ondevice?: (device: "phone" | "desktop") => void;
  } = $props();

  type Tab = "order" | "buttons" | "screen";
  let tab = $state<Tab>("order");
  // «Buttons» open: the preview shows every button of the group (themeHomeTab.svelte.ts).
  $effect(() => {
    homeTab.buttons = tab === "buttons";
    return () => {
      homeTab.buttons = false;
    };
  });
  let open = $state<string | null>(untrack(() => start));
  let openDesktop = $state<string | null>(null);
  /** The list the owner touched last: the preview shows its open row. */
  let touched = $state<HomeList>("phone");

  const HOME = "screens.cabinet.home";
  const read = (path: string) => keyValue(builder, `${HOME}.${path}`);
  const write = (path: string, value: unknown) =>
    onchange(setKey(builder, `${HOME}.${path}`, value));

  const phone = $derived(homeBlocksOf(builder, "phone", baseLooks.home_view));
  const desktopOn = $derived(hasDesktop(builder));
  const desktop = $derived(desktopOn ? homeBlocksOf(builder, "desktop") : []);
  /** What the phone's list draws there, for its rows and the choice of a width. */
  const onPhone = $derived(drawnOnPhone(phone));
  function widthsOf(list: HomeList, block: { type: string; width?: BlockWidth }): RowWidths {
    if (logoOnTop(list, block.type)) return {};
    const blocks: { type: string; width?: BlockWidth }[] = list === "desktop" ? desktop : phone;
    const widths = rowWidths(placeOf(block, blocks, movable), onPhone, list, desktopOn);
    if (block.type !== "sections") return widths;
    const on = sectionsOn(list);
    return {
      phone: on.includes("phone") ? widths.phone : undefined,
      desktop: on.includes("desktop") ? widths.desktop : undefined,
    };
  }
  /** The devices of a list without a menu: the sections stand there for it, whatever the eye. */
  const forMenu = $derived(devicesWithoutMenu(builder, baseLooks));
  const menuless = (list: HomeList) =>
    devicesOf(list, desktopOn).filter((device) => forMenu.includes(device));
  /** The devices of a list the sections are drawn on. */
  function sectionsOn(list: HomeList): Device[] {
    const block = (list === "desktop" ? desktop : phone).find(({ type }) => type === "sections");
    return block?.hidden ? menuless(list) : devicesOf(list, desktopOn);
  }
  /** Standing first it is drawn over the blocks, in the core's place: no width shows. */
  const logoOnTop = (list: HomeList, type: string) =>
    type === "logo" && (list === "desktop" ? desktop : phone)[0]?.type === "logo";
  const movable = $derived(movablePlugins(plugins, "home"));
  const change = (list: HomeList, next: Parameters<typeof withHomeBlocks>[2]) =>
    onchange(withHomeBlocks(builder, list, next));

  /** A list of its own device is looked at on that device. */
  function touch(list: HomeList) {
    touched = list;
    if (desktopOn) ondevice?.(list);
  }
  const widen = (list: HomeList, type: string, choice: DeviceWidth) =>
    change(list, (blocks) => withBlockWidth(blocks, type, choice, { list, plugins: movable }));
  /** What may stand in the empty place beside a block of the list. */
  function partnerOf(list: HomeList, type: string, device: Device) {
    const blocks = orderRows(list === "desktop" ? desktop : phone, movable);
    const top = blocks[0]?.type === "logo" ? ["logo"] : [];
    return rowPartner(
      blocks.filter((block) => !top.includes(block.type)),
      type,
      device,
      {
        onPhone,
        drawn: drawnBlocks(),
        // The group of buttons has no width of its own in the editor.
        whole: device === "phone" ? HOME_REGISTRY.wideOnPhone : ["actions"],
      }
    );
  }
  const partnerName = (list: HomeList, type: string, device: Device) => {
    const partner = partnerOf(list, type, device);
    return partner ? items[list].find((item) => item.key === partner.type)?.name : undefined;
  };

  const labels: BuilderOrderLabels = $derived({
    drag: (block) => at("theme_builder_home_block_drag", { block }),
    up: (block) => at("theme_builder_home_block_up", { block }),
    down: (block) => at("theme_builder_home_block_down", { block }),
    hide: (block) => at("theme_builder_home_block_hide", { block }),
    show: (block) => at("theme_builder_home_block_show", { block }),
    pinned: at("theme_builder_home_block_pinned"),
    moved: (block, place, total) => at("checkout_layout_moved", { block, place, total }),
    expand: (block) => at("theme_builder_home_block_expand", { block }),
  });

  const variantName = (type: HomeBlock, variant: string) => at(homeVariantKey(type, variant));
  /** The grey line under a row: its view and width, or why it is not seen. */
  function summary(list: "phone" | "desktop", block: HomeCompositionBlock) {
    const { type, variant, picture } = block;
    if (type === "actions") return at("theme_builder_home_block_actions_note");
    const off = offReason(type);
    if (off) return off;
    const parts: string[] = [];
    if (type === "sections" && menuless(list).length) parts.push(at("theme_builder_sections_menu"));
    if (variant && homeVariants(type).length > 1) parts.push(variantName(type, variant));
    parts.push(widthSummary(at, widthsOf(list, block)));
    if (picture) parts.push(at("theme_builder_picture_has"));
    return parts.join(" · ");
  }
  /** Why a block that is not hidden is not on the screen: its part is switched off. */
  function offReason(type: string): string {
    if (type !== "traffic" && type !== "premium_traffic") return "";
    const part = type === "traffic" ? "regular_traffic" : "premium_traffic";
    return shown(part) === "hidden" ? at("theme_builder_block_off_part") : "";
  }
  function itemsOf(list: HomeList): BuilderOrderItem[] {
    const blocks = list === "desktop" ? desktop : phone;
    const nameOf = (type: string) => at(homeBlockKey(type as HomeBlock));
    return orderRows(blocks, movable).map((block) => {
      const { type, hidden } = block;
      const plugin = movable.find((item) => item.block === (type as string));
      if (plugin)
        return pluginItem(
          at,
          builder,
          plugin,
          widthSummary(at, widthsOf(list, block)),
          blocks,
          nameOf
        );
      const stands = type === "sections" && menuless(list).length > 0;
      return {
        key: type,
        name: nameOf(type),
        note: hidden && !stands ? at("theme_builder_home_block_hidden") : summary(list, block),
        hidden: hidden && !stands,
        hideable: !stands && !HOME_REGISTRY.pinned.includes(type),
        expandable: true,
      };
    });
  }
  const items = $derived({
    phone: itemsOf("phone"),
    desktop: desktopOn ? itemsOf("desktop") : [],
  });
  /** Why an open row has no settings: nothing on the screen would show them. */
  function offText(item: BuilderOrderItem): string {
    if (item.dim) return item.note ?? "";
    return item.hidden ? at("theme_builder_block_off") : offReason(item.key);
  }
  $effect(() => {
    const list = desktopOn ? touched : "phone";
    const key = list === "desktop" ? openDesktop : open;
    showOpenRow(items[list], tab === "order" ? key : null, (type) =>
      items[list].some((item) => item.key === type && offText(item) !== "")
    );
  });
  onDestroy(() => showOpenRow());
  function toggle(list: HomeList, type: string, hidden = false) {
    touch(list);
    if (isPluginBlock(type)) onchange(withPluginHidden(builder, "home", type, !hidden));
    else {
      // The owner's own eye: no choice of a view gives this block back or takes it.
      compactHome[list].delete(type);
      onchange(toggledBlock(builder, type as HomeBlock, list));
    }
  }
  function choose(list: HomeList, type: HomeBlock, variant: string) {
    if (type === "subscription" && list === "phone") {
      const next = withSubscriptionView(builder, variant, view);
      const hid = variant === "compact" && view !== "compact" && compactHid();
      onchange(next, hid ? at("theme_builder_undo_compact") : "");
    } else onchange(changedBlock(builder, type, { variant }, list));
  }
  function move(list: HomeList, from: number, to: number) {
    touch(list);
    onchange(movedBlock(builder, from, to, list, movable));
  }
  function expand(list: HomeList, key: string) {
    // The group of buttons is set up on its own tab.
    if (key === "actions") {
      tab = "buttons";
      return;
    }
    touch(list);
    if (list === "desktop") openDesktop = openDesktop === key ? null : key;
    else open = open === key ? null : key;
  }

  const VISIBILITY: PartVisibility[] = ["auto", "visible", "hidden"];
  const shown = (part: string) => String(read(`subscription.show.${part}`) ?? "auto");
  const setPart = (part: string, value: string) =>
    write(`subscription.show.${part}`, value === "auto" ? undefined : value);
  const term = $derived(Boolean(read("subscription.term")));
  const view = $derived(phone.find((block) => block.type === "subscription")?.variant ?? "card");
  const balanceBlock = $derived(phone.some((block) => block.type === "balance" && !block.hidden));
  /** Where a part stands, or why it is not seen, when its name does not say it. */
  function partHint(part: string): string | undefined {
    if (part === "balance" && balanceBlock) return at("theme_builder_home_part_balance_block");
    // The core's card leaves the traffic to its block, and the premium one every view but «Compact».
    const drawn = part === "premium_traffic" ? view === "compact" : view !== "card";
    const type = { regular_traffic: "traffic", premium_traffic: "premium_traffic" }[part];
    const block = [...phone, ...desktop].some((item) => item.type === type && !item.hidden);
    if (type && !drawn && !block) return at("theme_builder_home_part_no_place");
    return undefined;
  }
</script>

{#snippet panel(list: HomeList, item: BuilderOrderItem)}
  {const text = $derived(offText(item))}
  {#if text}
    <ThemeBlockOff
      {at}
      {text}
      onshow={item.hidden ? () => toggle(list, item.key, true) : undefined}
    />
  {:else}
    {@render settings(list, item)}
  {/if}
  {#if item.key === "logo" && item.hidden && list === "phone"}
    <!-- The picture is the whole shop's: a hidden logo of the home screen keeps it. -->
    <ThemeLogoCard {at} {builder} {pictures} {onchange} />
  {/if}
{/snippet}
{#snippet settings(list: HomeList, item: BuilderOrderItem)}
  {const type = $derived(item.key as HomeBlock)}
  {const block = $derived(
    (list === "desktop" ? desktop : phone).find((entry) => entry.type === type)
  )}
  {const variants = $derived(homeVariants(type))}
  {#if type === "hero" && list === "phone"}
    <ThemeHeroCard {at} {builder} {pictures} {onchange} />
  {:else if variants.length > 1 && (list === "phone" || HOME_REGISTRY.layoutVariants.includes(type))}
    <BuilderOptionCards
      kind="variant"
      label={at("theme_builder_home_variant")}
      value={block?.variant ?? variants[0]}
      items={variants.map((value) => ({ value, label: variantName(type, value) }))}
      onchange={(value) => choose(list, type, value)}
    >
      {#snippet drawing(option, pressed)}
        <BuilderDrawing
          shapes={VARIANT_DRAWINGS[`${type}.${option.value}`] || []}
          active={pressed}
        />
      {/snippet}
    </BuilderOptionCards>
    {#if type === "subscription" && compactStandsAlone(builder, view)}
      <p class="cb-note" data-compact-note>{at("theme_builder_home_compact_note")}</p>
    {/if}
  {/if}
  {#if type === "logo" && list === "phone"}
    <ThemeLogoCard {at} {builder} {pictures} {onchange} />
  {/if}
  {#if type === "subscription" && list === "phone" && view === "card"}
    <BuilderSettingRow
      label={at("theme_builder_home_term")}
      hint={at("theme_builder_home_term_hint")}
      checked={term}
      onchange={(on) => write("subscription.term", on || undefined)}
    />
  {/if}
  {const widths = $derived(widthsOf(list, block ?? { type }))}
  {#if type === "sections" && menuless(list).length}
    {#each devicesOf(list, desktopOn).filter((device) => !forMenu.includes(device)) as device (device)}
      <BuilderSettingRow
        label={at(`theme_builder_sections_too_${device}`)}
        checked={!block?.hidden}
        onchange={() => {
          ondevice?.(device);
          onchange(toggledBlock(builder, type, list));
        }}
      />
    {/each}
  {/if}
  <ThemeWidthRows
    {at}
    {widths}
    note={logoOnTop(list, type)
      ? at("theme_builder_width_logo_top")
      : widths.phone && HOME_REGISTRY.wideOnPhone.includes(type)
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
  {#if !(HOME_REGISTRY.unoutlined as readonly string[] | undefined)?.includes(type)}
    <ThemeOutlineRow
      {at}
      value={block?.outline}
      onchange={(outline) => onchange(changedBlock(builder, type, { outline }, list, movable))}
    />
    <ThemePictureRow
      {at}
      block={item.name}
      value={block?.picture}
      {pictures}
      onchange={(picture) => onchange(changedBlock(builder, type, { picture }, list, movable))}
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
{#snippet phonePanel(item: BuilderOrderItem)}{@render panel("phone", item)}{/snippet}
{#snippet desktopPanel(item: BuilderOrderItem)}{@render panel("desktop", item)}{/snippet}

<ThemeComposerTabs
  tabs={["order", "buttons", "screen"] as const}
  label={at("theme_builder_home_tabs")}
  nameOf={(name) => at(`theme_builder_home_tab_${name}`)}
  bind:tab
>
  {#snippet children(tab: Tab)}
    {#if tab === "order"}
      <section class="cb-card" data-section="home-order">
        <!-- Without a computer's own list the phone's stands on both. -->
        <h3>
          {desktopOn ? at("theme_builder_home_order") : at("theme_builder_home_order_shared")}
        </h3>
        <div class="cb-card-body">
          <p class="cb-note">{at("theme_builder_home_order_hint")}</p>
          <BuilderOrderList
            label={at("theme_builder_home_order")}
            items={items.phone}
            {labels}
            expanded={open}
            pinnedRow={{
              key: "menu",
              name: at("theme_builder_home_menu"),
              note: at("theme_builder_home_menu_note"),
            }}
            panel={phonePanel}
            onmove={(from, to) => move("phone", from, to)}
            ontoggle={(type, hidden) => toggle("phone", type, hidden)}
            onexpand={(key) => expand("phone", key)}
          />
        </div>
        <BuilderSettingRow
          label={at("theme_builder_home_desktop")}
          hint={at("theme_builder_home_desktop_hint")}
          checked={desktopOn}
          onchange={(on) => {
            if (on) copyCompactHome();
            onchange(withDesktop(builder, on));
            if (on) ondevice?.("desktop");
          }}
        />
        {#if desktopOn}
          <div class="cb-card-body" data-section="home-order-desktop">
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

      <section class="cb-card cb-rows" data-section="subscription-parts">
        <h3>{at("theme_builder_home_parts")}</h3>
        {#each BUILDER_HOME_SUBSCRIPTION_PARTS as part (part)}
          <BuilderSettingRow label={at(`theme_builder_home_part_${part}`)} hint={partHint(part)}>
            <BuilderSegmented
              label={at(`theme_builder_home_part_${part}`)}
              labelHidden
              value={shown(part)}
              items={VISIBILITY.map((value) => ({
                value,
                label: at(`theme_builder_visibility_${value}`),
              }))}
              onchange={(value) => setPart(part, value)}
            />
          </BuilderSettingRow>
        {/each}
      </section>
    {:else if tab === "buttons"}
      <ThemeHomeButtons {at} {builder} {onchange} />
    {:else}
      <ThemeHomeScreen {at} {builder} {onchange} {ondevice} />
    {/if}
  {/snippet}
</ThemeComposerTabs>
