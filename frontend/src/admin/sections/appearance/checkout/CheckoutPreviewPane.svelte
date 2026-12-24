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
  import { Maximize2, Minimize2, Monitor, Smartphone } from "$components/ui/icons.js";
  import type { CheckoutFocus } from "../../../../webapp/checkout/checkoutFocus";
  import { createCheckoutTone } from "../../../../webapp/checkout/checkoutTone.svelte";
  import { pointAt } from "./checkoutPreviewFocus";
  import type { CheckoutLabels } from "./checkoutLabels";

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
  } = $props();

  // The editor stands at the end of the page, outside the shell whose class tells the
  // window that the theme is light.
  const tone = createCheckoutTone();
  const devices = $derived([
    { value: "phone", icon: Smartphone, name: at("checkout_layout_preview_phone") },
    { value: "desktop", icon: Monitor, name: at("checkout_layout_preview_desktop") },
  ] as const);
  let screen = $state<HTMLElement | null>(null);
  /** Its own class must not count: it follows the shell of the page. */
  const followShell = () => tone.follow(document.body);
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
    const viewport = screen?.querySelector(".checkout .scroll-area__viewport");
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
      const target = screen?.querySelector<HTMLElement>(
        header ? ".checkout .dialog-head" : "[data-focused]"
      );
      if (!gone && screen && target) stop = pointAt(target, screen);
    });
    return () => {
      gone = true;
      stop();
    };
  });
</script>

<div
  class={[["cb-preview", tone.value === "light" && "theme-light"], { "is-fill": fill }]}
  data-device={device}
  data-scenario={scenario}
  data-window={resolved.window[device]}
  data-backdrop={resolved.backdrop}
  data-flow={resolved.flow}
  data-haptics={resolved.haptics}
  data-tariffs={tariffsBlock?.view ?? null}
  {@attach followShell}
>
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
  <div class="cb-preview-bar">
    <div class="cb-preview-devices" role="group" aria-label={at("checkout_layout_preview_device")}>
      {#each devices as { value, icon: Icon, name } (value)}
        <button
          type="button"
          aria-label={name}
          title={name}
          aria-pressed={device === value}
          onclick={() => (device = value)}><Icon size={18} /></button
        >
      {/each}
    </div>
    {#if large}
      {const name = $derived(
        at(large.on ? "checkout_layout_preview_back" : "checkout_layout_preview_large")
      )}
      <button
        type="button"
        class="cb-preview-large"
        data-preview-large
        aria-label={name}
        title={name}
        onclick={large.toggle}
        >{#if large.on}<Minimize2 size={17} />{:else}<Maximize2 size={17} />{/if}</button
      >
    {/if}
  </div>
  {#if device === "phone"}
    <div class="cb-preview-phone">
      <div class="cb-preview-screen" bind:this={screen}>
        {#key tariff}
          <CheckoutLayoutPreview
            layout={shown}
            {scenario}
            device="phone"
            {language}
            tariffs={catalog}
            {description}
            {focus}
          />
        {/key}
      </div>
    </div>
  {:else}
    <div class="cb-preview-desk">
      <div class="cb-preview-desktop" bind:this={screen}>
        {#key tariff}
          <CheckoutLayoutPreview
            layout={shown}
            {scenario}
            device="desktop"
            {language}
            tariffs={catalog}
            {description}
            {focus}
          />
        {/key}
      </div>
    </div>
  {/if}
  <small class="cb-preview-note">{at("checkout_layout_preview_note")}</small>
</div>

<style>
  .cb-preview {
    position: relative;
    display: grid;
    gap: 12px;
    min-width: 0;
  }
  .cb-preview.is-fill {
    display: flex;
    flex-direction: column;
    height: 100%;
  }
  .cb-preview.is-fill .cb-preview-phone {
    flex: 1 1 0;
    align-self: center;
    min-height: 260px;
  }
  .cb-preview.is-fill .cb-preview-screen {
    height: 100%;
  }
  .cb-preview.is-fill .cb-preview-desk {
    flex: 1 1 0;
    min-height: 180px;
    container-type: size;
  }
  .cb-preview.is-fill .cb-preview-desktop {
    width: min(100cqw, 100cqh * 1.6);
  }
  .cb-preview.is-fill .cb-preview-note {
    margin-top: auto;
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
  /* The devices stay in the middle whether there is a button beside them or not. */
  .cb-preview-bar {
    display: grid;
    grid-template-columns: 1fr auto 1fr;
    align-items: center;
  }
  .cb-preview-large {
    display: grid;
    grid-column: 3;
    justify-self: end;
    place-items: center;
    width: 42px;
    height: 42px;
    padding: 0;
    border: 1px solid var(--admin-border);
    border-radius: 12px;
    background: var(--admin-bg);
    color: var(--admin-muted);
    cursor: pointer;
    transition: color 160ms ease;
  }
  .cb-preview-large:hover {
    color: var(--admin-text);
  }
  .cb-preview-devices {
    display: flex;
    grid-column: 2;
    gap: 2px;
    padding: 3px;
    border: 1px solid var(--admin-border);
    border-radius: 12px;
    background: var(--admin-bg);
  }
  .cb-preview-devices button {
    display: grid;
    place-items: center;
    width: 62px;
    height: 34px;
    padding: 0;
    border: 1px solid transparent;
    border-radius: 9px;
    background: transparent;
    color: var(--admin-muted);
    cursor: pointer;
    transition:
      background-color 160ms ease,
      color 160ms ease,
      border-color 160ms ease;
  }
  .cb-preview-devices button:hover {
    color: var(--admin-text);
  }
  .cb-preview-devices button[aria-pressed="true"] {
    border-color: var(--admin-border-strong);
    background: var(--admin-surface-2);
    color: var(--admin-text);
  }
  .cb-preview-large:focus-visible,
  .cb-preview-devices button:focus-visible {
    outline: 2px solid var(--admin-ring, var(--accent));
    outline-offset: 2px;
  }
  @media (pointer: coarse) {
    .cb-preview-devices button {
      height: 44px;
    }
  }
  .cb-preview-phone {
    justify-self: center;
    /* A little air on the sides keeps the frame clear of an overlay scrollbar. */
    width: min(calc(100% - 12px), var(--cb-preview-phone-width, 360px));
    padding: 8px;
    box-sizing: border-box;
    border: 1px solid var(--admin-border-strong);
    border-radius: 34px;
    background: color-mix(in srgb, var(--admin-bg) 60%, black);
  }
  .cb-preview-screen {
    position: relative;
    height: var(--cb-preview-screen-height, 640px);
    overflow: hidden;
    border-radius: 26px;
    background: var(--bg, var(--admin-bg));
    color: var(--text, var(--admin-text));
  }
  .cb-preview-screen > :global(*) {
    height: 100%;
  }
  .cb-preview-desk {
    display: grid;
    place-items: center;
    min-width: 0;
  }
  .cb-preview-desktop {
    position: relative;
    box-sizing: border-box;
    width: 100%;
    aspect-ratio: 1.6;
    overflow: hidden;
    border: 1px solid var(--admin-border-strong);
    border-radius: 14px;
    background: var(--bg, var(--admin-bg));
    color: var(--text, var(--admin-text));
  }
  .cb-preview-desktop > :global(.checkout-layout-preview) {
    height: 100%;
    min-height: 0;
  }
  .cb-preview-note {
    color: var(--admin-muted);
    font-size: 12px;
    line-height: 1.45;
  }
</style>
