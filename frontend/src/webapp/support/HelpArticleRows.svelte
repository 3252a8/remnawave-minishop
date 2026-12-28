<script lang="ts">
  import { ChevronRight } from "$components/ui/icons.js";
  import type { HelpArticle, SupportHelp } from "$lib/webapp/supportHelp.js";
  import { topicOf } from "$lib/webapp/supportHelp.js";

  let {
    articles,
    help,
    withTopic = false,
    onopen,
  }: {
    articles: HelpArticle[];
    help: SupportHelp;
    /** Names the topic under the title: in search results it says where an article is from. */
    withTopic?: boolean;
    onopen: (article: HelpArticle) => void;
  } = $props();
</script>

<ul class="help-rows" data-part="card" data-part-base="card">
  {#each articles as article (article.slug)}
    <li>
      <button
        type="button"
        class="help-row"
        data-part="list.row"
        data-help-article={article.slug}
        onclick={() => onopen(article)}
      >
        <span class="help-row-copy">
          <span class="help-row-title">{article.title}</span>
          {#if withTopic}<small>{topicOf(help, article)?.title}</small>{/if}
        </span>
        <ChevronRight size={17} aria-hidden="true" />
      </button>
    </li>
  {/each}
</ul>

<style>
  .help-rows {
    display: grid;
    margin: 0;
    padding: 0;
    overflow: hidden;
    border: 1px solid var(--border);
    border-radius: var(--radius-card);
    background: color-mix(in srgb, var(--panel-2) 92%, transparent);
    list-style: none;
  }
  li + li {
    border-top: 1px solid var(--border);
  }
  .help-row {
    display: flex;
    align-items: center;
    gap: 12px;
    width: 100%;
    min-height: 52px;
    padding: 10px 14px;
    border: 0;
    background: transparent;
    color: var(--text);
    font: inherit;
    font-size: 15px;
    line-height: 1.3;
    text-align: left;
    cursor: pointer;
  }
  .help-row:hover {
    background: var(--surface-hover);
  }
  .help-row:focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: -3px;
  }
  .help-row-copy {
    display: grid;
    flex: 1;
    gap: 2px;
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .help-row-title {
    font-weight: 600;
  }
  .help-row small {
    color: var(--muted);
    font-size: 12px;
  }
  .help-row > :global(svg) {
    flex: none;
    color: var(--muted);
  }
</style>
