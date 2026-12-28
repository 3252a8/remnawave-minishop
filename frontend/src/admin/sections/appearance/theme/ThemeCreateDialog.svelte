<script lang="ts">
  import { AdminButton, AdminField } from "$components/patterns/admin/index.js";
  import { Dialog, Input } from "$components/ui/index.js";
  import { Plus } from "$components/ui/icons.js";
  import type { ThemeEntry } from "$lib/admin/appearanceOptions";
  import { BUILDER_BASES, BUILDER_NAME_LIMIT, type BuilderBase } from "$lib/theme/builder";
  import type { Translate } from "$lib/webapp/types";
  import BuilderOptionCards from "../../../builder/BuilderOptionCards.svelte";

  // "New theme — where to start": a built-in theme as the base and a name. The base is
  // chosen once; other themes' looks come later by "Take from a theme…".
  let {
    at,
    open,
    themes,
    themeTitle,
    busy = false,
    failure = "",
    oncreate,
    onclose,
  }: {
    at: Translate;
    open: boolean;
    themes: ThemeEntry[];
    themeTitle: (theme: ThemeEntry) => string;
    busy?: boolean;
    failure?: string;
    oncreate: (base: BuilderBase, name: string) => void;
    onclose: () => void;
  } = $props();

  let base = $state<BuilderBase>("dark");
  let name = $state("");
  const bases = $derived(
    BUILDER_BASES.map((key) => themes.find((theme) => theme.key === key)).filter(
      (theme): theme is ThemeEntry => Boolean(theme)
    )
  );
  $effect(() => {
    if (!open) return;
    base = "dark";
    name = "";
  });
</script>

<Dialog
  {open}
  title={at("theme_builder_create")}
  description={at("theme_builder_create_hint")}
  class="admin-dialog theme-create-dialog"
  closeLabel={at("close")}
  {onclose}
>
  <form
    class="theme-create"
    id="theme-create-form"
    onsubmit={(event) => {
      event.preventDefault();
      if (name.trim()) oncreate(base, name.trim());
    }}
  >
    <BuilderOptionCards
      kind="base"
      label={at("theme_builder_create_base")}
      value={base}
      items={bases.map((theme) => ({
        value: theme.key,
        label: themeTitle(theme),
        hint: at(`theme_builder_base_${theme.key}`),
      }))}
      onchange={(value) => (base = value as BuilderBase)}
    >
      {#snippet drawing(item)}
        {const theme = $derived(bases.find((entry) => entry.key === item.value))}
        {const variant = $derived(String(theme?.active_variant || "dark"))}
        {const tokens = $derived({
          ...((theme?.tokens || {}) as Record<string, string>),
          ...(((theme?.variants || {}) as Record<string, Record<string, string>>)[variant] || {}),
        })}
        <span
          class="theme-base"
          style:background={tokens.bg || "var(--admin-bg)"}
          style:border-color={tokens.border || "var(--admin-border)"}
          ><i style:background={tokens.panel || "var(--admin-surface-2)"}></i></span
        >
      {/snippet}
    </BuilderOptionCards>
    <AdminField label={at("theme_builder_name")}
      ><Input
        bind:value={name}
        maxlength={BUILDER_NAME_LIMIT}
        placeholder={at("theme_builder_name_placeholder")}
        data-theme-name
      /></AdminField
    >
    {#if failure}<p class="theme-create-error" role="alert">{failure}</p>{/if}
  </form>
  {#snippet footer()}
    <div class="theme-create-actions">
      <AdminButton onclick={onclose}>{at("cancel")}</AdminButton>
      <AdminButton
        type="submit"
        form="theme-create-form"
        variant="primary"
        disabled={busy || !name.trim()}
        data-create><Plus size={14} />{at("theme_builder_create_submit")}</AdminButton
      >
    </div>
  {/snippet}
</Dialog>

<style>
  :global(.dialog-card.admin-dialog.theme-create-dialog) {
    width: min(640px, calc(100vw - 32px));
  }
  .theme-create {
    display: grid;
    gap: 14px;
  }
  .theme-base {
    display: flex;
    align-items: flex-end;
    width: 100%;
    max-width: 120px;
    height: 64px;
    padding: 9px;
    box-sizing: border-box;
    border: 1px solid;
    border-radius: 9px;
  }
  .theme-base i {
    width: 100%;
    height: 20px;
    border-radius: 5px;
  }
  .theme-create-error {
    margin: 0;
    color: var(--danger);
    font-size: 13px;
  }
  .theme-create-actions {
    display: flex;
    justify-content: flex-end;
    flex-wrap: wrap;
    gap: 8px;
  }
</style>
