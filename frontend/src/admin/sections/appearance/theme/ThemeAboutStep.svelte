<script lang="ts">
  import { Input, Textarea } from "$components/ui/index.js";
  import {
    BUILDER_DESCRIPTION_LIMIT,
    BUILDER_NAME_LIMIT,
    type ThemeBuilder,
  } from "$lib/theme/builder";
  import type { Translate } from "$lib/webapp/types";

  // The name and the description in the theme library: one field each, in the
  // admin's language.
  let {
    at,
    builder,
    nameMissing = false,
    themeKey = "",
    script = "",
    onchange,
  }: {
    at: Translate;
    builder: ThemeBuilder;
    nameMissing?: boolean;
    /** The key of the theme: its files, its address and its class; empty until it is saved. */
    themeKey?: string;
    /** Whether the theme carries JavaScript, and whether the shop allowed it. */
    script?: "" | "on" | "off";
    onchange: (next: ThemeBuilder) => void;
  } = $props();
</script>

<section class="cb-card" data-section="about">
  <h3>{at("theme_builder_name")}</h3>
  <div class="cb-card-body">
    <Input
      value={builder.name || ""}
      maxlength={BUILDER_NAME_LIMIT}
      aria-label={at("theme_builder_name")}
      placeholder={at("theme_builder_name_placeholder")}
      oninput={(event) => onchange({ ...builder, name: event.currentTarget.value })}
    />
    {#if nameMissing}<p class="cb-note is-error">{at("theme_builder_name_missing")}</p>{/if}
    {#if themeKey}<p class="cb-note" data-theme-key-line>
        {at("theme_builder_key")} <code>{themeKey}</code>. {at("theme_builder_key_hint")}
      </p>{/if}
  </div>
</section>
{#if script}
  <section class="cb-card" data-section="script" data-script={script}>
    <h3>{at("theme_builder_script")}</h3>
    <div class="cb-card-body">
      <p class="cb-note">{at(`theme_builder_script_${script}`)}</p>
    </div>
  </section>
{/if}
<section class="cb-card" data-section="description">
  <h3>{at("theme_builder_description")}</h3>
  <div class="cb-card-body">
    <Textarea
      value={builder.description || ""}
      rows={3}
      maxlength={BUILDER_DESCRIPTION_LIMIT}
      ariaLabel={at("theme_builder_description")}
      oninput={(event) => onchange({ ...builder, description: event.currentTarget.value })}
    />
    <p class="cb-note">{at("theme_builder_description_hint")}</p>
  </div>
</section>
