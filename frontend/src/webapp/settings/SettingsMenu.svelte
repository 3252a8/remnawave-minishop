<script lang="ts">
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import type { MenuButtonView, Translate } from "$lib/webapp/types.js";
  import MenuButtonIcon from "../MenuButtonIcon.svelte";
  import PreviewExample from "../PreviewExample.svelte";

  // The shop's own buttons as a view of a theme: «Buttons» in a row, or «A showcase» of
  // tiles, the icon of each drawn large behind its name.
  let {
    variant,
    buttons,
    example = false,
    onopen,
    t,
  }: {
    variant: "chips" | "showcase";
    buttons: readonly Pick<MenuButtonView, "id" | "icon" | "label">[];
    /** Drawn in the theme editor for a shop that has none (webapp/PreviewExample.svelte). */
    example?: boolean;
    onopen: (button: Pick<MenuButtonView, "id" | "icon" | "label">) => void;
    t: Translate;
  } = $props();
</script>

{#if variant === "chips"}
  <div class="settings-chips" data-part="settings.group">
    {#each buttons as button (button.id)}
      <Button
        variant="secondary"
        data-webapp-action={`menu-button-${button.id}`}
        onclick={() => onopen(button)}
      >
        <MenuButtonIcon icon={String(button.icon || "")} size={18} />
        <span>{button.label}</span>
        {#if example}<PreviewExample {t} />{/if}
      </Button>
    {/each}
  </div>
{:else}
  <div class="settings-showcase">
    <div class="settings-showcase-grid">
      {#each buttons as button (button.id)}
        <Card data-part="settings.group" class="settings-tile settings-shop">
          <span class="settings-shop-icon" aria-hidden="true"
            ><MenuButtonIcon icon={String(button.icon || "")} size={64} /></span
          >
          <button
            class="settings-open"
            type="button"
            data-webapp-action={`menu-button-${button.id}`}
            onclick={() => onopen(button)}
            >{button.label}{#if example}
              <PreviewExample {t} />{/if}</button
          >
        </Card>
      {/each}
    </div>
  </div>
{/if}
