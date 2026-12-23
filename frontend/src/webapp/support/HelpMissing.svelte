<script lang="ts">
  import Button from "$components/ui/button.svelte";
  import type { Translate } from "$lib/webapp/types.js";

  // An address that leads nowhere any more: a renamed article, a topic without articles.
  let { t, onhome }: { t: Translate; onhome: () => void } = $props();
</script>

<div class="help-missing" role="status">
  <strong>{t("wa_help_article_missing")}</strong>
  <p>{t("wa_help_article_missing_hint")}</p>
  <Button variant="secondary" onclick={onhome}>{t("wa_help_back")}</Button>
</div>

<style>
  .help-missing {
    display: grid;
    justify-items: start;
    gap: 10px;
  }
  p {
    margin: 0;
    color: var(--muted);
    font-size: 14px;
    line-height: 1.45;
  }
</style>
