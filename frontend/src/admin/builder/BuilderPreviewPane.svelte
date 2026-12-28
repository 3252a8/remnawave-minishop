<script lang="ts">
  import type { Snippet } from "svelte";
  import { Maximize2, Minimize2, Monitor, Smartphone } from "$components/ui/icons.js";

  // The preview of an appearance editor: a phone in its case or a computer screen,
  // the choice between them, the way to open it over the settings and a line about
  // the data it shows. What is on the screen is the editor's (`screen`).
  let {
    labels,
    device = $bindable<"phone" | "desktop">("phone"),
    fill = false,
    tone = "dark",
    attributes = {},
    screenNode = $bindable(null),
    large,
    top,
    tools,
    screen,
  }: {
    labels: {
      device: string;
      phone: string;
      desktop: string;
      note: string;
      large: string;
      back: string;
    };
    device?: "phone" | "desktop";
    /** Fill the parent's height: the phone frame takes what the rest leaves. */
    fill?: boolean;
    /** The admin's light theme: the screen's own colours follow it. */
    tone?: "light" | "dark";
    /** What the frame shows, as data attributes for themes and tests. */
    attributes?: Record<string, string | null | undefined>;
    /** The element the screen is drawn in: the editor scrolls and outlines in it. */
    screenNode?: HTMLElement | null;
    /** Offers to open the preview over the settings, and back. */
    large?: { on: boolean; toggle: () => void };
    /** Above the devices: the editor's own choices. */
    top?: Snippet;
    /** Beside the devices: what the preview shows (a state of the customer), saved nowhere. */
    tools?: Snippet;
    screen: Snippet<["phone" | "desktop"]>;
  } = $props();

  const devices = $derived([
    { value: "phone", icon: Smartphone, name: labels.phone },
    { value: "desktop", icon: Monitor, name: labels.desktop },
  ] as const);
</script>

<div
  class={[["cb-preview", tone === "light" && "theme-light"], { "is-fill": fill }]}
  data-device={device}
  {...attributes}
>
  {@render top?.()}
  <div class={["cb-preview-bar", { "has-tools": Boolean(tools) }]}>
    <div class="cb-preview-devices" role="group" aria-label={labels.device}>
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
    {@render tools?.()}
    {#if large}
      {const name = $derived(large.on ? labels.back : labels.large)}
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
      <div class="cb-preview-screen" bind:this={screenNode}>
        {@render screen("phone")}
      </div>
    </div>
  {:else}
    <div class="cb-preview-desk">
      <div class="cb-preview-desktop" bind:this={screenNode}>
        {@render screen("desktop")}
      </div>
    </div>
  {/if}
  <small class="cb-preview-note">{labels.note}</small>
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
  /* The devices stay in the middle whether there is a button beside them or not. */
  .cb-preview-bar {
    display: grid;
    grid-template-columns: 1fr auto 1fr;
    align-items: center;
  }
  /* With the editor's tools: they come first, whole, the devices beside them. */
  .cb-preview-bar.has-tools {
    /* A long name of a state is cut before the button at the end is pushed out. */
    grid-template-columns: minmax(0, max-content) auto minmax(42px, 1fr);
    gap: 8px;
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
    /* A body a shade off the panel in either scheme: mixed with black it vanished
       into the dark panel. */
    background: color-mix(in srgb, var(--admin-text) 30%, var(--admin-bg));
  }
  .cb-preview-screen {
    position: relative;
    height: var(--cb-preview-screen-height, 640px);
    overflow: hidden;
    border-radius: 26px;
    /* The round corners do not cut the glass of the page in the frame; a mask does. */
    mask: linear-gradient(#000 0 0);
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
    mask: linear-gradient(#000 0 0);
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
