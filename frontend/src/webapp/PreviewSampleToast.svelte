<script lang="ts">
  import { toast } from "svelte-sonner";
  import { previewToast } from "$lib/webapp/builderPreview.svelte";
  import { shellState } from "$lib/webapp/shellState.svelte";
  import type { Translate } from "$lib/webapp/types.js";

  // A sample notice in the theme editor's preview («Windows and notices»): the cabinet's own
  // (the Toaster of App.svelte), where the theme puts it. It stays longer than a real one, as
  // the owner looks up from the settings first.
  let { t }: { t: Translate } = $props();

  const SHOWN_MS = 5000;
  let shown = 0;
  $effect(() => {
    const { count } = previewToast;
    // A frame opened anew asks for it before the screen is there.
    if (!shellState.data || count === shown) return;
    shown = count;
    toast.dismiss();
    if (count) toast(t("wa_preview_toast"), { duration: SHOWN_MS });
  });
</script>
