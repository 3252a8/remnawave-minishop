<script lang="ts">
  import Button from "$components/ui/button.svelte";
  import Dialog from "$components/ui/dialog.svelte";
  import { closePreviewDialog, previewDialog } from "$lib/webapp/builderPreview.svelte";
  import type { Translate } from "$lib/webapp/types.js";

  // A sample window of the cabinet in the theme editor's preview («Windows and notices»):
  // it opens where the theme says, over the shade the theme gives. The focus stays in the
  // editor: the slider that opened it goes on listening to the arrows.
  let { t }: { t: Translate } = $props();
</script>

<Dialog
  open={previewDialog.open}
  focusOnOpen={false}
  title={t("wa_preview_dialog_title")}
  description={t("wa_preview_dialog_text")}
  closeLabel={t("wa_close")}
  onclose={closePreviewDialog}
  class="payment-dialog-card"
>
  <div class="payment-dialog-body">
    <Button class="wide" data-preview-dialog-ok="" onclick={closePreviewDialog}>
      {t("wa_close")}
    </Button>
  </div>
</Dialog>
