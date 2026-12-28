<script lang="ts">
  import { tick } from "svelte";
  import {
    CHECKOUT_SCENARIOS,
    type CheckoutLayout,
    type CheckoutScenario,
  } from "$lib/checkout/layout";
  import { normalizeCheckoutLayout, resolveCheckoutScenario } from "$lib/checkout/resolve";
  import { withCurrentTariffKeys } from "$lib/admin/checkoutLayoutEditor";
  import type { CheckoutPreviewTariffs } from "$lib/checkout/previewTariffs";
  import CheckoutLayoutPreview from "../../../../webapp/checkout/CheckoutLayoutPreview.svelte";
  import type { Translate } from "$lib/webapp/types";
  import type { CheckoutFocus } from "../../../../webapp/checkout/checkoutFocus";
  import { createCheckoutTone } from "../../../../webapp/parts/checkoutTone.svelte";
  import { pointAt } from "$lib/builder/previewFocus";
  import type { CheckoutLabels } from "./checkoutLabels";
  import BuilderPreviewPane from "../../../builder/BuilderPreviewPane.svelte";
  import MiniAppFrame from "../../../builder/MiniAppFrame.svelte";
  import { AdminSelect } from "$components/patterns/admin/index.js";
  import type { ThemeCatalog } from "$lib/admin/appearanceOptions";
  import { builderPreviewUrl } from "$lib/admin/themeEditor";
  import type { BuilderPreviewMessage } from "$lib/webapp/builderPreview.svelte";
  import { localizedThemeName } from "$lib/webapp/themeStyle";

  // The live preview: the real purchase window component rendered with the
  // shop's tariffs (demo data until they load) inside a device frame, for any
  // scenario, on a phone or a desktop.
  let {
    at,
    labels,
    layout,
    language = "ru",
    fill = false,
    tariffs = null,
    tariff = "",
    description = "",
    scenario = $bindable<CheckoutScenario>("first_purchase"),
    device = $bindable<"phone" | "desktop">("phone"),
    scenarioChoice = true,
    focus = null,
    large,
    themes = null,
    theme = $bindable(""),
  }: {
    at: Translate;
    labels: CheckoutLabels;
    layout: CheckoutLayout;
    language?: string;
    /** Fill the parent's height: the phone frame takes what the rest leaves. */
    fill?: boolean;
    /** The shop's tariff catalog, from the admin tariffs store. */
    tariffs?: CheckoutPreviewTariffs | null;
    /** The tariff to start with: the one whose look is being set. */
    tariff?: string;
    /** The store's subscription description; empty when it is switched off. */
    description?: string;
    scenario?: CheckoutScenario;
    device?: "phone" | "desktop";
    /** Scenario chips; the editor hides them, its steps already pick the screen. */
    scenarioChoice?: boolean;
    /** The block to show: the frame scrolls to it and outlines it for a moment. */
    focus?: CheckoutFocus | null;
    /** Offers to open the preview over the settings, and back. */
    large?: { on: boolean; toggle: () => void };
    /** The shop's themes: «Show in a theme» offers every one of them. */
    themes?: ThemeCatalog | null;
    /**
     * The theme the window is drawn in, by the real Mini App in a frame; empty, the
     * editor draws it itself.
     */
    theme?: string;
  } = $props();

  const themeChoices = $derived((themes?.themes || []).filter((entry) => !entry.variant_alias_for));
  const themeEntry = $derived(themeChoices.find((entry) => entry.key === theme));
  const appSrc = $derived(builderPreviewUrl(window.location));

  /** What the Mini App in the frame draws: the shop with the chosen theme and the window. */
  function appMessage(shownOn: "phone" | "desktop"): Omit<BuilderPreviewMessage, "type"> {
    return {
      key: theme,
      catalog: { default_theme: theme, themes: themeChoices },
      css: "",
      variant: themeEntry?.active_variant === "light" ? "light" : "dark",
      screen: "home",
      checkout: {
        layout: shown,
        scenario,
        device: shownOn,
        tariffs: catalog,
        description,
        language,
      },
    };
  }

  // The editor stands at the end of the page, outside the shell whose class tells the
  // window that the theme is light.
  const tone = createCheckoutTone();
  const frameLabels = $derived({
    device: at("checkout_layout_preview_device"),
    phone: at("checkout_layout_preview_phone"),
    desktop: at("checkout_layout_preview_desktop"),
    note: at("checkout_layout_preview_note"),
    large: at("checkout_layout_preview_large"),
    back: at("checkout_layout_preview_back"),
  });
  let screenNode = $state<HTMLElement | null>(null);
  /** Its own class must not count: it follows the shell of the page. */
  $effect(() => tone.follow(document.body));
  const chipsId = $props.id();
  // What the frame shows, also exposed as data attributes for themes and tests.
  const resolved = $derived(
    resolveCheckoutScenario(normalizeCheckoutLayout(layout) || layout, scenario)
  );
  // A renamed tariff keeps the look stored under its former key, as in the shop.
  const shown = $derived(withCurrentTariffKeys(layout, tariffs?.tariffs));
  const catalog = $derived(tariffs && tariff ? { ...tariffs, defaultTariff: tariff } : tariffs);
  const tariffsBlock = $derived(resolved.blocks.find((block) => block.type === "tariffs"));

  // Another screen opens at its top, not where the one before was scrolled to.
  $effect(() => {
    void scenario;
    const viewport = screenNode?.querySelector(".checkout .scroll-area__viewport");
    if (viewport) viewport.scrollTop = 0;
  });

  $effect(() => {
    if (!focus) return;
    const header = focus.type === "header";
    void focus.stamp;
    let stop = () => {};
    let gone = false;
    // The window opens the step of the block first.
    void tick().then(() => {
      const target = screenNode?.querySelector<HTMLElement>(
        header ? ".checkout .dialog-head" : "[data-focused]"
      );
      if (!gone && screenNode && target) stop = pointAt(target, screenNode);
    });
    return () => {
      gone = true;
      stop();
    };
  });
</script>

<BuilderPreviewPane
  labels={frameLabels}
  bind:device
  {fill}
  tone={tone.value === "light" ? "light" : "dark"}
  bind:screenNode
  {large}
  attributes={{
    "data-scenario": scenario,
    "data-window": resolved.window[device],
    "data-backdrop": resolved.backdrop,
    "data-flow": resolved.flow,
    "data-haptics": resolved.haptics,
    "data-tariffs": tariffsBlock?.view ?? null,
  }}
>
  {#snippet top()}
    {#if themeChoices.length}<div class="cb-preview-theme">
        <span id={`${chipsId}-theme`}>{at("checkout_layout_preview_theme")}</span>
        <AdminSelect
          controlSize="md"
          value={themeEntry ? theme : ""}
          items={[
            { value: "", label: at("checkout_layout_preview_theme_none") },
            ...themeChoices.map((entry) => ({
              value: entry.key,
              label: localizedThemeName(entry, language) || entry.key,
            })),
          ]}
          ariaLabel={at("checkout_layout_preview_theme")}
          onValueChange={(value) => (theme = value)}
        />
      </div>{/if}
    {#if scenarioChoice}<div class="cb-preview-chips" role="group" aria-labelledby={chipsId}>
        <span class="sr-only" id={chipsId}>{at("checkout_layout_preview_scenario")}</span>
        {#each CHECKOUT_SCENARIOS as item (item)}
          <button
            type="button"
            class="cb-preview-chip"
            aria-pressed={scenario === item}
            onclick={() => (scenario = item)}>{labels.scenarios[item].short}</button
          >
        {/each}
      </div>{/if}
  {/snippet}
  {#snippet screen(shownOn)}
    {#if themeEntry}
      <MiniAppFrame
        title={at("checkout_layout_preview_theme_title")}
        src={appSrc}
        message={appMessage(shownOn)}
        device={shownOn}
        {screenNode}
        frameClass="cb-theme-frame"
      />
    {:else}
      {#key tariff}
        <CheckoutLayoutPreview
          layout={shown}
          {scenario}
          device={shownOn}
          {language}
          tariffs={catalog}
          {description}
          {focus}
        />
      {/key}
    {/if}
  {/snippet}
</BuilderPreviewPane>

<style>
  .cb-preview-theme {
    display: flex;
    align-items: center;
    gap: 8px;
    color: var(--admin-muted);
    font-size: 12px;
    font-weight: 650;
  }
  .cb-preview-theme > :global(:last-child) {
    flex: 1;
    min-width: 0;
  }
  .cb-preview-chips {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }
  .cb-preview-chip {
    min-height: 30px;
    padding: 0 11px;
    border: 1px solid var(--admin-border-strong);
    border-radius: 999px;
    background: transparent;
    color: var(--admin-muted);
    font: inherit;
    font-size: 12px;
    font-weight: 650;
    cursor: pointer;
    transition:
      border-color 160ms ease,
      color 160ms ease,
      background-color 160ms ease;
  }
  .cb-preview-chip:hover {
    color: var(--admin-text);
  }
  .cb-preview-chip[aria-pressed="true"] {
    border-color: var(--accent);
    background: color-mix(in srgb, var(--accent) 12%, transparent);
    color: var(--admin-text);
  }
  .cb-preview-chip:focus-visible {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: 2px;
  }
</style>
