<script lang="ts">
  import { ArrowLeft } from "$components/ui/icons.js";

  type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;

  // No menu (`launcher`): the way back to the home screen's tiles, in the header of
  // every other screen.
  let { onHome, t }: { onHome: () => void; t: Translate } = $props();
</script>

<button
  class="nav-head-button"
  data-part="nav.back"
  type="button"
  aria-label={t("wa_back")}
  title={t("wa_back")}
  onclick={onHome}
>
  <ArrowLeft size={22} />
</button>
