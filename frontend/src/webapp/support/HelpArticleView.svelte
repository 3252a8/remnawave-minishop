<script lang="ts">
  import { untrack } from "svelte";
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import Skeleton from "$components/ui/skeleton.svelte";
  import { Check, MessageSquarePlus } from "$components/ui/icons.js";
  import MarkdownArticle from "$components/patterns/webapp/MarkdownArticle.svelte";
  import { getSupportHelpStore } from "$lib/webapp/context.js";
  import { articleButton, type HelpActions, type HelpArticle } from "$lib/webapp/supportHelp.js";
  import type { Translate } from "$lib/webapp/types.js";

  let {
    article,
    actions = {},
    framed = true,
    t,
    onwrite,
    onhome,
  }: {
    article: HelpArticle;
    actions?: HelpActions;
    /** A card of its own; inside the desktop pane the article lies on the pane. */
    framed?: boolean;
    t: Translate;
    onwrite: () => void;
    onhome: () => void;
  } = $props();

  const store = getSupportHelpStore();
  const body = $derived(store.articleBody(article.slug));
  const action = $derived(articleButton(article, actions));
  let helped = $state(false);
  let heading = $state<HTMLHeadingElement | null>(null);

  function thank() {
    helped = true;
    void store.markHelped(article.slug);
  }

  $effect(() => {
    // Also after the owner has changed the help: the read text is dropped then.
    if (!body) void store.loadArticle(article.slug);
  });
  $effect(() => {
    void article.slug;
    untrack(() => {
      helped = false;
      // Not out of a field beside the page: the theme editor draws the screen in a frame.
      if (document.hasFocus()) heading?.focus({ preventScroll: true });
    });
  });
</script>

{#snippet content()}
  <h2 bind:this={heading} tabindex="-1">{article.title}</h2>
  {#if body && "markdown" in body}
    <MarkdownArticle markdown={body.markdown} guide />
    {#if action}
      <Button class="wide" data-help-action={article.action} onclick={action.run}
        >{action.label}</Button
      >
    {/if}
  {:else if body}
    <p class="help-article-failed" role="alert">{t("wa_help_article_failed")}</p>
    <Button variant="secondary" onclick={() => store.loadArticle(article.slug)}
      >{t("wa_retry")}</Button
    >
  {:else}
    <div class="help-article-loading" role="status" aria-label={t("wa_loading")}>
      <Skeleton width="92%" height="16px" />
      <Skeleton width="78%" height="16px" />
      <Skeleton width="86%" height="16px" />
      <Skeleton width="64%" height="16px" />
    </div>
  {/if}
{/snippet}

<div
  class={["help-article", { "is-framed": framed }]}
  data-help-view="article"
  data-part="support.article"
>
  {#if framed}
    <Card class="help-article-card">{@render content()}</Card>
  {:else}
    {@render content()}
  {/if}
  <div class="help-article-end">
    {#if helped}
      <p role="status">
        <span class="help-article-check"><Check size={18} aria-hidden="true" /></span>
        {t("wa_help_thanks")}
      </p>
      <Button variant="secondary" onclick={onhome}>{t("wa_help_back")}</Button>
    {:else}
      <Button variant="secondary" class="help-article-helped" onclick={thank}>
        <span class="help-article-check"><Check size={17} aria-hidden="true" /></span>
        {t("wa_help_helped")}
      </Button>
      <Button variant="secondary" class="help-article-write" onclick={onwrite}>
        <MessageSquarePlus size={17} aria-hidden="true" />
        {t("wa_help_write")}
      </Button>
    {/if}
  </div>
</div>

<style>
  .help-article,
  .help-article > :global(.help-article-card),
  .help-article-loading {
    display: grid;
    gap: 14px;
    min-width: 0;
  }
  .help-article.is-framed {
    gap: 12px;
  }
  .help-article > :global(.help-article-card) {
    padding: 18px 16px;
  }
  h2 {
    margin: 0;
    outline: none;
    font-size: 20px;
    line-height: 1.25;
    overflow-wrap: anywhere;
  }
  .help-article-loading {
    min-height: 220px;
    align-content: start;
    animation: help-appear 0.2s ease 0.15s backwards;
  }
  .help-article-failed {
    margin: 0;
    color: var(--muted);
  }
  .help-article-end {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    min-height: 46px;
  }
  .help-article:not(.is-framed) .help-article-end {
    margin-top: 8px;
    padding-top: 16px;
    border-top: 1px solid var(--border);
  }
  .help-article-end > :global(.help-article-helped) {
    flex: 1 1 120px;
  }
  .help-article-end > :global(.help-article-write) {
    flex: 2 1 190px;
  }
  .help-article-end p {
    display: flex;
    flex: 1 1 180px;
    align-items: center;
    gap: 8px;
    margin: 0;
    font-size: 14px;
  }
  .help-article-check {
    display: flex;
    color: var(--accent-readable, var(--accent));
  }
  @keyframes help-appear {
    from {
      opacity: 0;
    }
  }
</style>
