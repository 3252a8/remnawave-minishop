<script lang="ts">
  import {
    articleCountLabel,
    searchHelp,
    type HelpArticle,
    type SupportHelp,
  } from "$lib/webapp/supportHelp.js";
  import type { Translate } from "$lib/webapp/types.js";
  import HelpArticleRows from "./HelpArticleRows.svelte";

  let {
    help,
    query,
    language,
    t,
    onopen,
  }: {
    help: SupportHelp;
    query: string;
    language: string;
    t: Translate;
    onopen: (article: HelpArticle) => void;
  } = $props();

  const found = $derived(searchHelp(help, query));
</script>

<p class="help-results-note" role="status">
  {found.length
    ? t("wa_help_found", { articles: articleCountLabel(t, found.length, language) })
    : t("wa_help_not_found")}
</p>
{#if found.length}
  <HelpArticleRows articles={found} {help} withTopic {onopen} />
{/if}

<style>
  .help-results-note {
    margin: 0;
    color: var(--muted);
    font-size: 13px;
    line-height: 1.45;
  }
</style>
