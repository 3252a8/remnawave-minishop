<script lang="ts">
  import { X } from "$components/ui/icons.js";
  import {
    SPECIAL_STYLE_FIELDS,
    type CheckoutSpecialStyle,
    type CheckoutWindowStyle,
  } from "$lib/checkout/specialStyle";
  import type { Translate } from "$lib/webapp/types";
  import BuilderDrawing from "../../../builder/BuilderDrawing.svelte";
  import BuilderOptionCards from "../../../builder/BuilderOptionCards.svelte";
  import BuilderSegmented from "../../../builder/BuilderSegmented.svelte";
  import BuilderSettingRow from "../../../builder/BuilderSettingRow.svelte";
  import { windowStyleDrawing } from "./checkoutDrawings";

  // «Special style of the window»: off, the purchase window looks like the theme; on, a
  // short list of differences over any theme, on all six screens.
  type Field = (typeof SPECIAL_STYLE_FIELDS)[number];
  let {
    at,
    special,
    theme = null,
    disabled = false,
    onchange,
  }: {
    at: Translate;
    special: CheckoutSpecialStyle;
    /** The theme the preview shows: its name and how it draws the window. */
    theme?: { name: string; style: CheckoutWindowStyle } | null;
    disabled?: boolean;
    onchange: (next: CheckoutSpecialStyle) => void;
  } = $props();

  /** The values each difference offers, the first one added. */
  const VALUES: Record<Field, readonly (string | number)[]> = {
    surface: ["lines", "cards"],
    radius: [0],
    title_font: ["serif", "grotesque"],
    tiles: ["glass", "plain"],
    density: ["compact", "regular", "relaxed"],
    palette: ["paper", "studio"],
  };
  const set = $derived(SPECIAL_STYLE_FIELDS.filter((field) => special[field] !== undefined));
  const addable = $derived(SPECIAL_STYLE_FIELDS.filter((field) => special[field] === undefined));
  const valueLabel = (field: Field, value: string | number) =>
    at(`checkout_layout_style_${field}_${value}`);

  /** What the theme gives where the window has nothing of its own, inside a sentence. */
  function themeValue(field: Field): string {
    const style = theme?.style;
    if (!style) return "";
    const value =
      field === "surface"
        ? style.edges
        : field === "radius"
          ? style.corners === "square"
            ? 0
            : "theme"
          : style[field];
    const name = valueLabel(field, value);
    return name.charAt(0).toLowerCase() + name.slice(1);
  }

  function choose(mode: string) {
    if (mode === "theme") onchange({ ...special, enabled: false });
    // A special style without differences changes nothing: it starts with one.
    else if (set.length) onchange({ ...special, enabled: true });
    else onchange({ ...special, enabled: true, title_font: "serif" });
  }
  function put(field: Field, value: string | number | undefined) {
    const next = { ...special } as Record<string, unknown>;
    if (value === undefined) delete next[field];
    else next[field] = value;
    onchange(next as CheckoutSpecialStyle);
  }
</script>

<section class="cb-card" data-section="special-style">
  <div class="cb-card-body">
    <BuilderOptionCards
      kind="special-style"
      label={at("checkout_layout_step_style")}
      labelHidden
      value={special.enabled ? "special" : "theme"}
      items={[
        {
          value: "theme",
          label: at("checkout_layout_style_theme"),
          hint: at("checkout_layout_style_theme_hint"),
        },
        {
          value: "special",
          label: at("checkout_layout_style_special"),
          hint: at("checkout_layout_style_special_hint"),
        },
      ]}
      {disabled}
      onchange={choose}
    >
      {#snippet drawing(item, pressed)}
        <BuilderDrawing shapes={windowStyleDrawing(item.value)} active={pressed} />
      {/snippet}
    </BuilderOptionCards>
  </div>
</section>

{#if special.enabled}
  <section class="cb-card" data-section="style-differences">
    <h3>
      {at("checkout_layout_style_differences")}
      <small class="cb-style-count">{set.length}</small>
    </h3>
    <div class="cb-rows">
      {#each set as field (field)}
        <BuilderSettingRow
          label={at(`checkout_layout_style_${field}`)}
          hint={theme
            ? at("checkout_layout_style_in_theme", { theme: theme.name, value: themeValue(field) })
            : ""}
        >
          <span class="cb-style-control" data-style={field}>
            <BuilderSegmented
              label={at(`checkout_layout_style_${field}`)}
              labelHidden
              value={String(special[field])}
              items={VALUES[field].map((value) => ({
                value: String(value),
                label: valueLabel(field, value),
              }))}
              {disabled}
              onchange={(value) => put(field, field === "radius" ? Number(value) : value)}
            />
            <button
              type="button"
              class="cb-style-remove"
              data-remove={field}
              aria-label={at("checkout_layout_style_remove", {
                name: at(`checkout_layout_style_${field}`),
              })}
              title={at("checkout_layout_style_remove", {
                name: at(`checkout_layout_style_${field}`),
              })}
              {disabled}
              onclick={() => put(field, undefined)}><X size={16} /></button
            >
          </span>
        </BuilderSettingRow>
      {/each}
    </div>
    {#if addable.length}
      <div class="cb-style-add">
        <span>{at("checkout_layout_style_add")}</span>
        {#each addable as field (field)}
          <button
            type="button"
            class="cb-style-add-button"
            data-add={field}
            {disabled}
            onclick={() => put(field, VALUES[field][0])}
            >+ {at(`checkout_layout_style_${field}`)}</button
          >
        {/each}
      </div>
    {/if}
  </section>
{/if}
<p class="cb-note">{at("checkout_layout_style_note")}</p>

<style>
  .cb-style-count {
    margin-left: 8px;
    color: var(--admin-muted);
    font-size: 12px;
    font-weight: 500;
  }
  .cb-style-control {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  /* The choices take the row: as wide as their words, they would never stand in one line. */
  .cb-style-control > :global(.cb-segmented-field) {
    flex: 1;
  }
  .cb-style-remove {
    display: inline-grid;
    flex: none;
    place-items: center;
    width: 34px;
    height: 34px;
    border: 0;
    border-radius: 9px;
    background: transparent;
    color: var(--admin-muted);
    cursor: pointer;
  }
  .cb-style-remove:hover:not(:disabled) {
    background: var(--admin-surface-2);
    color: var(--admin-text);
  }
  .cb-style-add {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    padding: 12px 20px 16px;
    color: var(--admin-muted);
    font-size: 13px;
  }
  .cb-style-add-button {
    padding: 6px 12px;
    border: 1px solid var(--admin-border);
    border-radius: 999px;
    border-radius: calc(0.5lh + 7px);
    background: var(--admin-bg);
    color: var(--admin-text);
    font: inherit;
    font-size: 13px;
    cursor: pointer;
  }
  .cb-style-add-button:hover:not(:disabled) {
    background: var(--admin-surface-2);
  }
</style>
