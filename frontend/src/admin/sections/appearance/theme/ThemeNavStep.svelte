<script lang="ts">
  import { keyValue, setKey } from "$lib/builder/edits";
  import {
    movedItem,
    navItemEntries,
    navItemRows,
    toggledItem,
    type MenuPluginPage,
  } from "$lib/admin/themeNavEditor";
  import {
    BUILDER_NAV_FORMATS,
    type BuilderNavFormat,
    type BuilderNavItem,
    type BuilderNavPhone,
    type ThemeBuilder,
  } from "$lib/theme/builder";
  import {
    NAV_HEIGHT_DEFAULT,
    NAV_HEIGHT_RANGE,
    NAV_ICON_DEFAULT,
    NAV_ICON_RANGE,
    THEME_SHELL_SETTINGS,
    type NavDesktop,
    type NavPlace,
  } from "$lib/theme/looks";
  import {
    NAV_DESKTOP_SETTINGS,
    NAV_PHONE_SETTINGS,
    navItemPinned,
    navLabelsShown,
    navPlaceOf,
    navSettingsShown,
  } from "$lib/theme/nav";
  import type { Translate } from "$lib/webapp/types";
  import BuilderOptionCards from "../../../builder/BuilderOptionCards.svelte";
  import BuilderOrderList, {
    type BuilderOrderItem,
    type BuilderOrderLabels,
  } from "../../../builder/BuilderOrderList.svelte";
  import BuilderSegmented from "../../../builder/BuilderSegmented.svelte";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
  import BuilderStepSlider from "../../../builder/BuilderStepSlider.svelte";

  // «Navigation»: the menu of the cabinet as a whole (lib/theme/nav.ts). Its format
  // on a phone; how its items look: the edge it stands at, the island's alignment, the
  // mark of the current item, the labels and the sizes, each only where the formats
  // chosen draw it; the format on a computer and the order of the items.
  let {
    at,
    builder,
    baseLooks = {},
    pages = [],
    ondevice,
    onopen,
    onchange,
  }: {
    at: Translate;
    builder: ThemeBuilder;
    /** The base's own settings, by their name in `looks`. */
    baseLooks?: Record<string, string>;
    /** The pages plugins put in the menu. */
    pages?: readonly MenuPluginPage[];
    /** The preview turns to the device a setting is of. */
    ondevice?: (device: "phone" | "desktop") => void;
    /** A setting of the menu's items was chosen: one that folds is shown open. */
    onopen?: () => void;
    onchange: (next: ThemeBuilder) => void;
  } = $props();

  const PHONE = "screens.cabinet.nav.phone";
  const phone = $derived((keyValue(builder, PHONE) as BuilderNavPhone | undefined) || {});
  function writePhone(name: string, value: unknown) {
    turnTo(name);
    const next = { ...phone, [name]: value };
    for (const key of Object.keys(next))
      if (next[key as keyof typeof next] === undefined) delete next[key as keyof typeof next];
    onchange(setKey(builder, PHONE, Object.keys(next).length ? next : undefined));
  }
  /** The base's value, or the core's: choosing it writes nothing. */
  const baseOf = (name: keyof typeof THEME_SHELL_SETTINGS) =>
    baseLooks[name] ?? THEME_SHELL_SETTINGS[name].default;
  /** Windows 95 and ASCII mark the current item their own way: none of the choices is it. */
  const baseActive = $derived(
    baseLooks.surface && baseLooks.surface !== "plain" ? "" : baseOf("nav_active")
  );
  const LEGACY: Record<string, string> = { floating: "island", docked: "bar" };
  const baseFormat = $derived(LEGACY[baseOf("nav")] ?? baseOf("nav"));
  const format = $derived(phone.format ?? baseFormat);
  const choose = (name: string, base: string) => (value: string) =>
    writePhone(name, value === base ? undefined : value);

  const formats = $derived(
    BUILDER_NAV_FORMATS.map((value) => ({
      value,
      label: at(`theme_builder_nav_format_${value}`),
      hint: at(`theme_builder_nav_format_${value}_hint`),
    }))
  );
  // The edge: the base's, else the format's own; choosing it writes nothing.
  const basePlace = $derived(baseLooks.nav_place as NavPlace | undefined);
  const placeOf = (value: BuilderNavFormat) => navPlaceOf(value, phone.place ?? basePlace);
  const place = $derived(placeOf(format as BuilderNavFormat));
  const choosePlace = (value: string) =>
    writePhone(
      "place",
      value === navPlaceOf(format as BuilderNavFormat, basePlace) ? undefined : value
    );
  const position = $derived(phone.position ?? baseOf("nav_pos"));
  const segments = (name: "nav_active" | "nav_labels" | "nav_place" | "nav_pos", prefix: string) =>
    Object.keys(THEME_SHELL_SETTINGS[name].values).map((value) => ({
      value,
      label: at(`${prefix}_${value}`),
    }));
  const steps = ([from, to, step]: readonly [number, number, number]) => {
    const out: { value: string; label: string }[] = [];
    for (let value = from; value <= to; value += step)
      out.push({ value: String(value), label: String(value) });
    return out;
  };
  const size = (name: "height" | "icon", core: number) => (value: string) =>
    writePhone(name, Number(value) === core ? undefined : Number(value));

  const DESKTOP = "screens.cabinet.nav.desktop.format";
  const desktop = $derived(String(keyValue(builder, DESKTOP) ?? baseOf("nav_desktop")));
  const shown = $derived(navSettingsShown(format as BuilderNavFormat, desktop as NavDesktop));
  /** A setting only one of the formats draws is looked at there; one of both stays where it is. */
  function turnTo(name: string) {
    const drawnIn = (settings: readonly string[]) => settings.includes(name);
    const onPhone = name === "format" || drawnIn(NAV_PHONE_SETTINGS[format as BuilderNavFormat]);
    if (onPhone !== drawnIn(NAV_DESKTOP_SETTINGS[desktop as NavDesktop]))
      ondevice?.(onPhone ? "phone" : "desktop");
    if (name === "active" || name === "icon") onopen?.();
  }
  // The labels: without «As in the core» where it would repeat another value.
  const labelsOffered = $derived(navLabelsShown(format as BuilderNavFormat, desktop as NavDesktop));
  const labels = $derived.by(() => {
    const value = phone.labels ?? baseOf("nav_labels");
    return value === "auto" ? labelsOffered.own : value;
  });
  const desktopFormats = $derived(
    Object.keys(THEME_SHELL_SETTINGS.nav_desktop.values).map((value) => ({
      value,
      label: at(`theme_builder_nav_desktop_${value}`),
      hint: at(`theme_builder_nav_desktop_${value}_hint`),
    }))
  );

  const ITEMS = "screens.cabinet.nav.items";
  const written = $derived(keyValue(builder, ITEMS) as BuilderNavItem[] | undefined);
  const rows = $derived(navItemRows(written, pages));
  const nameOf = (row: { id: string; plugin: boolean; label: string }) =>
    row.plugin ? row.label || row.id : at(`theme_builder_nav_item_${row.id}`);
  const orderLabels: BuilderOrderLabels = $derived({
    drag: (block) => at("theme_builder_home_block_drag", { block }),
    up: (block) => at("theme_builder_home_block_up", { block }),
    down: (block) => at("theme_builder_home_block_down", { block }),
    hide: (block) => at("theme_builder_home_block_hide", { block }),
    show: (block) => at("theme_builder_home_block_show", { block }),
    pinned: at("theme_builder_nav_item_pinned"),
    moved: (block, place, total) => at("checkout_layout_moved", { block, place, total }),
  });
  const orderItems = $derived(
    rows.map((row): BuilderOrderItem => ({
      key: row.id,
      name: nameOf(row),
      note: row.hidden
        ? at("theme_builder_home_block_hidden")
        : row.plugin
          ? at("theme_builder_nav_item_plugin")
          : "",
      hidden: row.hidden,
      hideable: !navItemPinned(row.id),
    }))
  );
  const writeItems = (next: typeof rows) =>
    onchange(setKey(builder, ITEMS, navItemEntries(next, written, pages)));
</script>

<section class="cb-card" data-section="nav-format">
  <h3>{at("theme_builder_nav_phone")}</h3>
  <div class="cb-card-body">
    <BuilderOptionCards
      kind="nav-format"
      label={at("theme_builder_nav_phone")}
      labelHidden
      value={format}
      items={formats}
      onchange={choose("format", baseFormat)}
    >
      {#snippet drawing(item)}
        <span
          class="theme-nav-phone"
          data-format={item.value}
          data-place={placeOf(item.value as BuilderNavFormat)}
          data-align={item.value === "island" ? position : undefined}><i></i><i></i><i></i></span
        >
      {/snippet}
    </BuilderOptionCards>
  </div>
</section>

<section class="cb-card" data-section="nav-look">
  <h3>{at("theme_builder_nav_look")}</h3>
  <div class="cb-card-body">
    {#if place}
      <BuilderSettingRow label={at("theme_builder_nav_place")}>
        <BuilderSegmented
          label={at("theme_builder_nav_place")}
          labelHidden
          value={place}
          items={segments("nav_place", "theme_builder_nav_place")}
          onchange={choosePlace}
        />
      </BuilderSettingRow>
    {/if}
    {#if shown.has("position")}
      <BuilderSettingRow label={at("theme_builder_nav_pos")}>
        <BuilderSegmented
          label={at("theme_builder_nav_pos")}
          labelHidden
          value={position}
          items={segments("nav_pos", "theme_builder_nav_pos")}
          onchange={choose("position", baseOf("nav_pos"))}
        />
      </BuilderSettingRow>
    {/if}
    {#if shown.has("active")}
      <BuilderSettingRow label={at("theme_builder_nav_active")}>
        <BuilderSegmented
          label={at("theme_builder_nav_active")}
          labelHidden
          value={phone.active ?? baseActive}
          items={segments("nav_active", "theme_builder_nav_active")}
          onchange={choose("active", baseActive)}
        />
      </BuilderSettingRow>
    {/if}
    {#if shown.has("labels")}
      <BuilderSettingRow label={at("theme_builder_nav_labels")}>
        <BuilderSegmented
          label={at("theme_builder_nav_labels")}
          labelHidden
          value={labels}
          items={segments("nav_labels", "theme_builder_nav_labels").filter((item) =>
            (labelsOffered.values as string[]).includes(item.value)
          )}
          onchange={choose("labels", baseOf("nav_labels"))}
        />
      </BuilderSettingRow>
    {/if}
    {#if shown.has("height")}
      <BuilderSettingRow label={at("theme_builder_nav_height")}>
        <BuilderStepSlider
          label={at("theme_builder_nav_height")}
          value={String(phone.height ?? NAV_HEIGHT_DEFAULT)}
          items={steps(NAV_HEIGHT_RANGE)}
          onchange={size("height", NAV_HEIGHT_DEFAULT)}
        />
      </BuilderSettingRow>
    {/if}
    <BuilderSettingRow label={at("theme_builder_nav_icon")}>
      <BuilderStepSlider
        label={at("theme_builder_nav_icon")}
        value={String(phone.icon ?? NAV_ICON_DEFAULT)}
        items={steps(NAV_ICON_RANGE)}
        onchange={size("icon", NAV_ICON_DEFAULT)}
      />
    </BuilderSettingRow>
    <p class="cb-note">{at("theme_builder_nav_look_note")}</p>
  </div>
</section>

<section class="cb-card" data-section="nav-desktop">
  <h3>{at("theme_builder_nav_desktop")}</h3>
  <div class="cb-card-body">
    <BuilderOptionCards
      kind="nav-desktop"
      label={at("theme_builder_nav_desktop")}
      labelHidden
      value={desktop}
      items={desktopFormats}
      onchange={(value) => {
        onchange(setKey(builder, DESKTOP, value === baseOf("nav_desktop") ? undefined : value));
        ondevice?.("desktop");
      }}
    >
      {#snippet drawing(item)}
        <span class="theme-nav-desktop" data-format={item.value}><i></i><i></i><i></i></span>
      {/snippet}
    </BuilderOptionCards>
  </div>
</section>

<section class="cb-card" data-section="nav-items">
  <h3>{at("theme_builder_nav_items")}</h3>
  <div class="cb-card-body">
    <BuilderOrderList
      label={at("theme_builder_nav_items")}
      items={orderItems}
      labels={orderLabels}
      onmove={(from, to) => writeItems(movedItem(rows, from, to))}
      ontoggle={(id) => writeItems(toggledItem(rows, id))}
    />
    <p class="cb-note">{at("theme_builder_nav_items_note")}</p>
  </div>
</section>

<style>
  /* Pictures of the formats: a phone or a screen with the menu where it stands. */
  .theme-nav-phone,
  .theme-nav-desktop {
    position: relative;
    display: block;
    margin: 6px auto;
    border: 1.5px solid color-mix(in srgb, var(--admin-text) 40%, transparent);
  }
  .theme-nav-phone {
    width: 48px;
    height: 72px;
    border-radius: 10px;
  }
  .theme-nav-desktop {
    width: 88px;
    height: 56px;
    border-radius: 6px;
  }
  i {
    position: absolute;
    display: none;
    background: color-mix(in srgb, var(--admin-text) 35%, transparent);
  }
  i:first-child {
    display: block;
  }
  [data-format="bar"] i:first-child {
    right: 0;
    bottom: 0;
    left: 0;
    height: 9px;
    border-radius: 0 0 8px 8px;
  }
  [data-format="bar"][data-place="top"] i:first-child {
    top: 0;
    bottom: auto;
    border-radius: 8px 8px 0 0;
  }
  [data-format="island"] i:first-child {
    right: 5px;
    bottom: 5px;
    left: 5px;
    height: 9px;
    border-radius: 5px;
  }
  [data-format="island"][data-place="top"] i:first-child {
    top: 5px;
    bottom: auto;
  }
  [data-align="center"] i:first-child {
    right: 13px;
    left: 13px;
  }
  [data-align="left"] i:first-child {
    right: 21px;
  }
  [data-align="right"] i:first-child {
    left: 21px;
  }
  [data-format="column"] i:first-child {
    top: 0;
    bottom: 0;
    left: 0;
    width: 18px;
    border-radius: 4px 0 0 4px;
  }
  [data-format="launcher"] i:first-child {
    top: 5px;
    left: 5px;
    width: 9px;
    height: 7px;
    border-radius: 2px;
  }
  /* The sheet with the sections two to a row, and its handle. */
  [data-format="sheet"] i:first-child {
    right: 0;
    bottom: 0;
    left: 0;
    height: 38px;
    border-radius: 6px 6px 8px 8px;
    opacity: 0.45;
  }
  [data-format="sheet"] i:nth-child(2) {
    display: block;
    bottom: 32px;
    left: 17px;
    width: 11px;
    height: 2px;
    border-radius: 1px;
  }
  [data-format="sheet"] i:nth-child(3) {
    display: block;
    right: 5px;
    bottom: 5px;
    left: 5px;
    height: 22px;
    background:
      linear-gradient(var(--nav-tile), var(--nav-tile)) left top,
      linear-gradient(var(--nav-tile), var(--nav-tile)) right top,
      linear-gradient(var(--nav-tile), var(--nav-tile)) left bottom,
      linear-gradient(var(--nav-tile), var(--nav-tile)) right bottom;
    background-repeat: no-repeat;
    background-size: calc(50% - 1.5px) 9.5px;
    --nav-tile: color-mix(in srgb, var(--admin-text) 45%, transparent);
  }
  [data-format="fab"] i:first-child {
    right: 5px;
    bottom: 5px;
    width: 12px;
    height: 12px;
    border-radius: 50%;
  }
  [data-format="fab"] i:nth-child(2),
  [data-format="fab"] i:nth-child(3) {
    display: block;
    width: 7px;
    height: 7px;
    border-radius: 50%;
    opacity: 0.7;
  }
  [data-format="fab"] i:nth-child(2) {
    right: 20px;
    bottom: 8px;
  }
  [data-format="fab"] i:nth-child(3) {
    right: 8px;
    bottom: 20px;
  }
  [data-format="seg"] i:first-child {
    top: 5px;
    right: 10px;
    left: 10px;
    height: 7px;
    border-radius: 4px;
  }
  [data-format="seg"][data-place="bottom"] i:first-child {
    top: auto;
    bottom: 5px;
  }
  [data-format="launcher"] i:nth-child(2),
  [data-format="launcher"] i:nth-child(3) {
    display: block;
    top: 18px;
    width: 14px;
    height: 14px;
    border-radius: 3px;
  }
  [data-format="launcher"] i:nth-child(2) {
    left: 8px;
  }
  [data-format="launcher"] i:nth-child(3) {
    right: 8px;
  }
  .theme-nav-desktop[data-format="topbar"] i:first-child {
    top: 5px;
    right: 22px;
    left: 22px;
    height: 7px;
    border-radius: 4px;
  }
  .theme-nav-desktop[data-format="launcher"] i:nth-child(2),
  .theme-nav-desktop[data-format="launcher"] i:nth-child(3) {
    top: 20px;
  }
  .theme-nav-desktop[data-format="launcher"] i:nth-child(2) {
    left: 24px;
  }
  .theme-nav-desktop[data-format="launcher"] i:nth-child(3) {
    right: 24px;
  }
</style>
