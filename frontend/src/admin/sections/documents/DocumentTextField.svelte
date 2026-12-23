<script lang="ts">
  import { adminRichTextLabels } from "$lib/admin/richTextLabels.js";
  import RichTextEditor from "$lib/richtext/RichTextEditor.svelte";
  import { markdownFormat } from "$lib/richtext/markdownFormat.js";
  import type { Translate } from "$lib/webapp/types.js";

  let {
    at,
    value = $bindable(""),
    placeholder,
    error = "",
  }: { at: Translate; value?: string; placeholder: string; error?: string } = $props();

  const id = $props.id();
  const labels = $derived(
    adminRichTextLabels(at, {
      sourceOn: at("documents_source_on", {}, "Markdown"),
      sourceOff: at("documents_source_off", {}, "Editor"),
      heading: at("documents_format_heading"),
      steps: at("documents_format_steps"),
    })
  );
</script>

<!-- Not a <label>: a click on its words would press the first button of the toolbar. -->
<div
  class={["document-text", { "has-error": Boolean(error) }]}
  role="group"
  aria-labelledby={id}
  data-field="markdown"
>
  <span class="document-text-label" {id}>{at("documents_text")}</span>
  <RichTextEditor
    {value}
    onInput={(next) => (value = next)}
    {labels}
    format={markdownFormat}
    showSource
    documentBlocks
    minHeight="clamp(200px, 38dvh, 420px)"
    {placeholder}
  />
  {#if error}<small role="alert">{at(error)}</small>{/if}
</div>

<style>
  .document-text {
    display: grid;
    gap: 6px;
    min-width: 0;
  }
  .document-text-label {
    color: var(--admin-text);
    font-size: 13px;
    font-weight: 600;
  }
  .has-error :global(.rt-surface) {
    border-color: var(--danger);
  }
  small {
    color: var(--danger);
    font-size: 12px;
    line-height: 1.4;
  }
</style>
