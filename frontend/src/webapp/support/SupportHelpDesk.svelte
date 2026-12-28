<script lang="ts">
  import type { Snippet } from "svelte";
  import type { Attachment } from "svelte/attachments";
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import Skeleton from "$components/ui/skeleton.svelte";
  import { ArrowLeft } from "$components/ui/icons.js";
  import type { SupportView } from "$lib/webapp/routes.js";
  import {
    articleCountLabel,
    HELP_QUERY_MIN_LENGTH,
    topicArticles,
    topicOf,
    type HelpActions,
    type HelpArticle,
    type HelpTopic,
    type SupportHelp,
  } from "$lib/webapp/supportHelp.js";
  import type { Translate } from "$lib/webapp/types.js";
  import HelpArticleRows from "./HelpArticleRows.svelte";
  import HelpArticleView from "./HelpArticleView.svelte";
  import HelpMissing from "./HelpMissing.svelte";
  import HelpResults from "./HelpResults.svelte";
  import HelpSearch from "./HelpSearch.svelte";
  import HelpTopicIcon from "./HelpTopicIcon.svelte";

  // On a computer the topics and the search stay at the left; a list, an article or the
  // new ticket opens beside them.
  let {
    help,
    view,
    query = $bindable(""),
    language,
    actions = {},
    form,
    t,
    measure,
    ontopic,
    onarticle,
    onback,
    onwrite,
    onhome,
  }: {
    help: SupportHelp | null;
    view: SupportView;
    query?: string;
    language: string;
    actions?: HelpActions;
    form: Snippet;
    t: Translate;
    /** For a block of a theme's arrangement: the width it has decides on its view. */
    measure?: Attachment<HTMLElement>;
    ontopic: (topic: HelpTopic) => void;
    onarticle: (article: HelpArticle) => void;
    onback: (parent?: SupportView) => void;
    onwrite: (article: HelpArticle) => void;
    onhome: () => void;
  } = $props();

  const article = $derived(
    view.name === "article" ? help?.articles.find((item) => item.slug === view.slug) : undefined
  );
  const topic = $derived(
    view.name === "topic"
      ? help?.topics.find((item) => item.id === view.id)
      : article && help
        ? topicOf(help, article)
        : view.name === "home"
          ? help?.topics[0]
          : undefined
  );
  // Typing opens the results over whatever is at the right; opening one of them, a topic
  // or the form closes them again and leaves the words in the field.
  let results = $state(false);
  const searching = $derived(results && query.trim().length >= HELP_QUERY_MIN_LENGTH);

  function search(value: string) {
    query = value;
    results = true;
  }
  $effect(() => {
    void view;
    results = false;
  });
</script>

<Card data-part="support.help" class="support-help-desk" aria-busy={!help} {@attach measure}>
  <!-- A grid of its own: a theme may put its title bar into the card before it. -->
  <div class="help-desk-columns">
    <aside>
      <h2>{t("wa_help_title")}</h2>
      {#if help}
        <HelpSearch bind:query={() => query, search} {t} />
        <nav aria-label={t("wa_help_topics")}>
          {#each help.topics as item (item.id)}
            <button
              type="button"
              class="help-desk-topic"
              data-part="list.row"
              data-state={!searching && topic?.id === item.id ? "active" : undefined}
              data-help-topic={item.id}
              aria-current={!searching && topic?.id === item.id ? "true" : undefined}
              onclick={() => {
                results = false;
                ontopic(item);
              }}
            >
              <span class="help-desk-icon"><HelpTopicIcon icon={item.icon} size={19} /></span>
              <span>
                <strong>{item.title}</strong>
                <small>{articleCountLabel(t, topicArticles(help, item.id).length, language)}</small>
              </span>
            </button>
          {/each}
        </nav>
      {:else}
        <div class="help-desk-loading" role="status" aria-label={t("wa_loading")}>
          <Skeleton height="46px" />
          {#each Array(4) as _, index (index)}<Skeleton height="50px" />{/each}
        </div>
      {/if}
    </aside>
    <div class="help-desk-pane">
      {#if help && searching}
        <h2>{t("wa_help_search_title")}</h2>
        <HelpResults {help} {query} {language} {t} onopen={onarticle} />
      {:else if view.name === "new"}
        <h2>{t("wa_support_new_ticket")}</h2>
        <div class="help-desk-form">{@render form()}</div>
      {:else if !help}
        <div class="help-desk-loading">
          <Skeleton width="40%" height="22px" />
          <Skeleton height="156px" />
        </div>
      {:else if view.name === "article" && article}
        <div class="help-desk-article">
          <Button
            variant="ghost"
            class="help-desk-back"
            data-part="screen.back"
            onclick={() => onback(topic ? { name: "topic", id: topic.id } : undefined)}
          >
            <ArrowLeft size={16} aria-hidden="true" />{topic?.title ?? t("wa_back")}
          </Button>
          <HelpArticleView
            {article}
            {actions}
            framed={false}
            {t}
            onwrite={() => onwrite(article)}
            {onhome}
          />
        </div>
      {:else if view.name !== "article" && topic}
        <h2>{topic.title}</h2>
        <HelpArticleRows articles={topicArticles(help, topic.id)} {help} onopen={onarticle} />
      {:else}
        <HelpMissing {t} {onhome} />
      {/if}
    </div>
  </div>
</Card>

<style>
  :global(.card.support-help-desk) {
    padding: 0;
  }
  .help-desk-columns {
    display: grid;
    grid-template-columns: minmax(232px, 280px) minmax(0, 1fr);
  }
  aside,
  .help-desk-pane,
  .help-desk-loading {
    display: grid;
    align-content: start;
    gap: 12px;
    min-width: 0;
  }
  aside {
    padding: 16px;
    border-right: 1px solid var(--border);
  }
  .help-desk-pane {
    gap: 14px;
    padding: 20px 24px;
  }
  h2 {
    margin: 0;
    font-size: 18px;
    line-height: 1.25;
  }
  aside h2 {
    font-size: 16px;
  }
  nav {
    display: grid;
    gap: 4px;
  }
  .help-desk-topic {
    display: flex;
    align-items: center;
    gap: 12px;
    width: 100%;
    min-height: 50px;
    padding: 8px 12px;
    border: 0;
    border-radius: var(--radius-inner);
    background: transparent;
    color: var(--text);
    font: inherit;
    line-height: 1.3;
    text-align: left;
    cursor: pointer;
  }
  .help-desk-topic:hover {
    background: var(--surface-hover);
  }
  .help-desk-topic[aria-current] {
    background: color-mix(in srgb, var(--accent) 12%, transparent);
  }
  .help-desk-topic:focus-visible {
    outline: 2px solid var(--accent-readable, var(--accent));
    outline-offset: 2px;
  }
  .help-desk-topic > span:last-child {
    display: grid;
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .help-desk-topic strong {
    font-size: 14px;
    font-weight: 600;
  }
  .help-desk-topic small {
    color: var(--muted);
    font-size: 12px;
  }
  .help-desk-icon {
    display: flex;
    flex: none;
    color: var(--accent-readable, var(--accent));
  }
  .help-desk-article,
  .help-desk-form {
    display: grid;
    gap: 14px;
    min-width: 0;
    max-width: 620px;
  }
  .help-desk-article > :global(.btn.help-desk-back) {
    justify-self: start;
    min-height: 32px;
    margin-inline-start: -8px;
    padding: 0 8px;
    color: var(--muted);
    font-size: 13px;
    font-weight: 600;
    text-align: left;
  }
  .help-desk-article > :global(.btn.help-desk-back:hover) {
    color: var(--text);
  }
  /* The form is the one of the full screen; here the pane is its frame. */
  .help-desk-form :global(.support-create-panel) {
    border: 0;
    background: transparent;
  }
  .help-desk-form :global(.support-create-panel-inner) {
    gap: 14px;
    padding: 0;
  }
  .help-desk-form :global(.support-create-details) {
    max-height: none;
    overflow: visible;
  }
  .help-desk-form :global(.support-create-message-field) {
    /* The send button stays on the screen with the fields of a payment above it. */
    grid-template-rows: auto clamp(200px, calc(100dvh - 540px), 420px);
  }
</style>
