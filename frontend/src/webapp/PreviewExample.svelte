<script lang="ts">
  import type { Translate } from "$lib/webapp/types.js";

  // The mark of an example in the editor's preview: something the demo's customer would
  // not have now, drawn so a setting shows (`previewExamples`, builderPreview.svelte.ts).
  let { t }: { t: Translate } = $props();
</script>

<span class="preview-example" data-preview-example>{t("wa_preview_example")}</span>

<style>
  .preview-example {
    flex: none;
    margin-inline-start: 2px;
    padding: 1px 6px;
    border: 1px dashed currentColor;
    border-radius: 999px;
    font-size: 10px;
    font-weight: 600;
    line-height: 1.4;
    letter-spacing: 0;
    text-transform: none;
    opacity: 0.75;
  }
</style>
