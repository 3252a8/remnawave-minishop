<script lang="ts">
  import { onDestroy } from "svelte";
  import { AdminButton, AdminSelect } from "$components/patterns/admin/index.js";
  import { ColorInput, Input } from "$components/ui/index.js";
  import { STATUS_PREVIEW } from "$lib/admin/themeDevicesEditor";
  import type { CheckoutPictures } from "$lib/admin/checkoutPictures.svelte";
  import { heroPreview } from "$lib/admin/themeHeroEditor.svelte";
  import {
    isStatusText,
    STATUS_COLORS,
    STATUS_FORMS,
    STATUS_PLACES,
    STATUS_STATES,
    STATUS_TEXT_LIMIT,
    type BuilderDevicesParams,
    type StatusColor,
    type StatusState,
  } from "$lib/theme/devicesParams";
  import { HEADING_FORMS, STATUS_ICONS, STATUS_STATE_COLORS } from "$lib/webapp/devicesStatus";
  import { STAGE_PHONES } from "$lib/webapp/devicesViews";
  import type { Translate } from "$lib/webapp/types";
  import MenuButtonIcon from "../../../../webapp/MenuButtonIcon.svelte";
  import BuilderDrawing from "../../../builder/BuilderDrawing.svelte";
  import BuilderOptionCards from "../../../builder/BuilderOptionCards.svelte";
  import BuilderSegmented from "../../../builder/BuilderSegmented.svelte";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
  import { STATUS_FORM_DRAWINGS } from "./screenDrawings";
  import ThemeIconPicker from "./ThemeIconPicker.svelte";
  import ThemeMediaPicker from "./ThemeMediaPicker.svelte";

  // «Places» of «Devices»: the figure of «Stage», the line «3 of 5» and the status — its form, where it stands
  // and, for each state, its text, icon and colour. A chosen state is what the preview
  // shows, so every one of them can be looked at.
  let {
    at,
    params,
    view,
    pictures,
    onchange,
  }: {
    at: Translate;
    params: BuilderDevicesParams;
    view: string;
    pictures: CheckoutPictures;
    onchange: (path: string, value: unknown) => void;
  } = $props();

  const NAME = "theme_builder_devices";
  let shown = $state<StatusState>("available");
  let picking = $state(false);

  const status = $derived(params.status || {});
  const form = $derived(status.form ?? "text");
  const own = $derived(status.states?.[shown] || {});
  const colour = $derived(own.color?.startsWith("#") ? "own" : own.color || "");
  const text = $derived(own.text ?? "");
  /** What the server would not take: kept in the field, not in the draft. */
  let refused = $state("");

  const put = (field: "text" | "icon" | "color", value: string | undefined) =>
    onchange(`status.states.${shown}.${field}`, value || undefined);
  function look(next: StatusState) {
    shown = next;
    refused = "";
    heroPreview.state = STATUS_PREVIEW[next];
  }
  function write(value: string) {
    refused = isStatusText(value) ? "" : value;
    if (!refused) put("text", value);
  }
  // The state is of these rows only: the preview is the demo's own again without them.
  onDestroy(() => {
    if (shown !== "available" && heroPreview.state === STATUS_PREVIEW[shown])
      heroPreview.state = "";
  });
</script>

{#if view === "stage"}
  <BuilderSettingRow label={at(`${NAME}_figure`)}>
    <ThemeMediaPicker
      {at}
      kind="stage"
      label={at(`${NAME}_figure`)}
      none={at(`${NAME}_figure_phones`)}
      nonePicture={STAGE_PHONES}
      value={params.figure ?? ""}
      {pictures}
      onchange={(value) => onchange("figure", !value || value === STAGE_PHONES ? undefined : value)}
    />
  </BuilderSettingRow>
{/if}
{#if view === "stage" || view === "line"}
  <p class="cb-note" data-count-off>{at(`${NAME}_count_off`)}</p>
{:else}
  <BuilderSettingRow
    label={at(`${NAME}_count`)}
    checked={params.count ?? true}
    onchange={(on) => onchange("count", on ? undefined : false)}
  />
{/if}
<BuilderOptionCards
  kind="status-form"
  label={at(`${NAME}_status`)}
  value={form}
  items={STATUS_FORMS.map((value) => ({ value, label: at(`${NAME}_status_form_${value}`) }))}
  onchange={(value) => onchange("status.form", value === "text" ? undefined : value)}
>
  {#snippet drawing(item, pressed)}
    <BuilderDrawing shapes={STATUS_FORM_DRAWINGS[item.value]} active={pressed} />
  {/snippet}
</BuilderOptionCards>
{#if HEADING_FORMS.includes(form)}
  <BuilderSettingRow label={at(`${NAME}_status_place`)}>
    <BuilderSegmented
      label={at(`${NAME}_status_place`)}
      labelHidden
      value={status.place ?? "below"}
      items={STATUS_PLACES.map((value) => ({ value, label: at(`${NAME}_status_place_${value}`) }))}
      onchange={(value) => onchange("status.place", value === "below" ? undefined : value)}
    />
  </BuilderSettingRow>
{/if}
{#if form !== "none"}
  <div class="theme-status" data-status-state={shown}>
    <BuilderSettingRow label={at(`${NAME}_status_state`)} hint={at(`${NAME}_status_state_hint`)}>
      <BuilderSegmented
        label={at(`${NAME}_status_state`)}
        labelHidden
        value={shown}
        items={STATUS_STATES.map((value) => ({
          value,
          label: at(`${NAME}_status_state_${value}`),
        }))}
        onchange={(value) => look(value as StatusState)}
      />
    </BuilderSettingRow>
    <BuilderSettingRow
      label={at(`${NAME}_status_text`)}
      hint={shown === "reached"
        ? `${at(`${NAME}_status_text_hint`)}. ${at(`${NAME}_status_text_reached_hint`)}`
        : at(`${NAME}_status_text_hint`)}
      wide
    >
      <Input
        value={refused || text}
        maxlength={STATUS_TEXT_LIMIT}
        placeholder={at(`${NAME}_status_text_core`)}
        aria-label={at(`${NAME}_status_text`)}
        aria-invalid={Boolean(refused)}
        data-status-text
        oninput={(event: Event & { currentTarget: HTMLInputElement }) =>
          write(event.currentTarget.value)}
      />
      {#if refused}<p class="cb-note" role="alert">{at(`${NAME}_status_text_wrong`)}</p>{/if}
    </BuilderSettingRow>
    {#if form !== "dot"}
      <BuilderSettingRow
        label={at(`${NAME}_status_icon`)}
        reset={own.icon
          ? { label: at(`${NAME}_status_icon_core`), onclick: () => put("icon", undefined) }
          : undefined}
      >
        <AdminButton size="sm" data-status-icon onclick={() => (picking = true)}>
          <MenuButtonIcon
            icon={own.icon || (form === "text" ? "" : STATUS_ICONS[shown])}
            size={16}
          />
          {at(`${NAME}_status_icon_choose`)}
        </AdminButton>
      </BuilderSettingRow>
    {/if}
    <BuilderSettingRow label={at(`${NAME}_status_color`)}>
      <div class="theme-status-color">
        <AdminSelect
          ariaLabel={at(`${NAME}_status_color`)}
          value={colour || "core"}
          items={["core", ...STATUS_COLORS, "own"].map((value) => ({
            value,
            label: at(`${NAME}_status_color_${value}`),
          }))}
          onValueChange={(value: string) =>
            put("color", value === "core" ? undefined : value === "own" ? "#ff6b8b" : value)}
        />
        {#if colour === "own"}
          <ColorInput
            value={own.color}
            translate={at}
            ariaLabel={at(`${NAME}_status_color`)}
            oninput={(event) =>
              /^#[0-9a-fA-F]{6}$/.test(event.currentTarget.value) &&
              put("color", event.currentTarget.value.toLowerCase())}
          />
        {:else}
          <i
            aria-hidden="true"
            data-color={(colour as StatusColor) ||
              (form === "text" && shown === "unlimited" ? "success" : STATUS_STATE_COLORS[shown])}
          ></i>
        {/if}
      </div>
    </BuilderSettingRow>
  </div>
  <ThemeIconPicker
    {at}
    open={picking}
    description={at(`${NAME}_status_state_${shown}`)}
    value={own.icon || ""}
    core={form === "text" ? "" : STATUS_ICONS[shown]}
    onclose={() => (picking = false)}
    onselect={(name) => {
      picking = false;
      put("icon", name);
    }}
  />
{/if}

<style>
  .theme-status {
    display: grid;
    border: 1px solid var(--admin-border);
    border-radius: 13px;
  }
  .theme-status-color {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: center;
    gap: 10px;
  }
  .theme-status-color > i {
    width: 22px;
    height: 22px;
    border-radius: 7px;
    background: var(--muted);
  }
  .theme-status-color > i[data-color="accent"] {
    background: var(--accent);
  }
  .theme-status-color > i[data-color="success"] {
    background: var(--success-text);
  }
  .theme-status-color > i[data-color="warning"] {
    background: var(--warning-text);
  }
  .theme-status-color > i[data-color="danger"] {
    background: var(--danger-text);
  }
</style>
