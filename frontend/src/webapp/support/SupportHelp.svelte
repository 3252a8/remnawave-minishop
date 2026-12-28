<script lang="ts">
  import type { Attachment } from "svelte/attachments";
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import Skeleton from "$components/ui/skeleton.svelte";
  import {
    articleCountLabel,
    HELP_QUERY_MIN_LENGTH,
    startArticles,
    topicArticles,
    type HelpArticle,
    type HelpTopic,
    type SupportHelp,
  } from "$lib/webapp/supportHelp.js";
  import type { Translate } from "$lib/webapp/types.js";
  import HelpArticleRows from "./HelpArticleRows.svelte";
  import HelpResults from "./HelpResults.svelte";
  import HelpSearch from "./HelpSearch.svelte";
  import HelpTopicIcon from "./HelpTopicIcon.svelte";

  // The start of the help as one card: search, topics, a few articles to begin with.
  let {
    help,
    query = $bindable(""),
    language,
    t,
    measure,
    ontopic,
    onarticle,
  }: {
    /** `null` while the help is being loaded: the card keeps its place. */
    help: SupportHelp | null;
    query?: string;
    language: string;
    t: Translate;
    /** For a block of a theme's arrangement: the width it has decides on its view. */
    measure?: Attachment<HTMLElement>;
    ontopic: (topic: HelpTopic) => void;
    onarticle: (article: HelpArticle) => void;
  } = $props();

  const searching = $derived(query.trim().length >= HELP_QUERY_MIN_LENGTH);
</script>

<Card data-part="support.help" class="support-help-card" aria-busy={!help} {@attach measure}>
  <h2>{t("wa_help_title")}</h2>
  {#if !help}
    <div class="help-loading" role="status" aria-label={t("wa_loading")}>
      <Skeleton height="46px" />
      <div class="help-topics">
        {#each Array(4) as _, index (index)}<Skeleton height="88px" />{/each}
      </div>
      <Skeleton height="156px" />
    </div>
  {:else}
    <HelpSearch bind:query {t} />
    {#if searching}
      <div class="help-found">
        <HelpResults {help} {query} {language} {t} onopen={onarticle} />
        <Button variant="secondary" onclick={() => (query = "")}>{t("wa_help_all_topics")}</Button>
      </div>
    {:else}
      <nav class="help-topics" aria-label={t("wa_help_topics")}>
        {#each help.topics as topic (topic.id)}
          <Button
            variant="secondary"
            class="help-topic"
            data-part="support.topic"
            data-help-topic={topic.id}
            onclick={() => ontopic(topic)}
          >
            <span class="help-topic-icon"><HelpTopicIcon icon={topic.icon} /></span>
            <span class="help-topic-copy">
              <span>{topic.title}</span>
              <small>{articleCountLabel(t, topicArticles(help, topic.id).length, language)}</small>
            </span>
          </Button>
        {/each}
      </nav>
      <section class="help-start">
        <h3>{t("wa_help_start")}</h3>
        <HelpArticleRows articles={startArticles(help)} {help} onopen={onarticle} />
      </section>
    {/if}
  {/if}
</Card>

<style>
  :global(.card.support-help-card) {
    display: grid;
    gap: 12px;
    min-width: 0;
    container: support-help / inline-size;
  }
  h2,
  h3 {
    margin: 0;
    font-size: 16px;
    line-height: 1.25;
  }
  h3 {
    color: var(--muted);
    font-size: 13px;
    font-weight: 600;
  }
  .help-loading,
  .help-found,
  .help-start {
    display: grid;
    gap: 12px;
    min-width: 0;
  }
  .help-loading {
    animation: help-appear 0.2s ease 0.18s backwards;
  }
  .help-start {
    gap: 8px;
  }
  .help-topics {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
  }
  .help-topics > :global(.help-topic) {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    justify-content: flex-start;
    gap: var(--role-space-2, 8px);
    min-width: 0;
    height: auto;
    min-height: 88px;
    padding: var(--role-space-3, 12px);
    text-align: left;
    white-space: normal;
  }
  .help-topic-icon {
    display: flex;
    color: var(--accent-readable, var(--accent));
  }
  .help-topic-copy {
    display: grid;
    gap: 2px;
    min-width: 0;
    font-size: 14px;
    line-height: 1.25;
    overflow-wrap: anywhere;
  }
  .help-topic-copy small {
    color: var(--muted);
    font-size: 12px;
    font-weight: 400;
  }
  /* A third of the row on a small computer: a tile of 90 px would break its words. */
  @container support-help (max-width: 239.98px) {
    .help-topics {
      grid-template-columns: minmax(0, 1fr);
    }
    .help-topics > :global(.help-topic) {
      flex-direction: row;
      min-height: 0;
    }
  }
  @keyframes help-appear {
    from {
      opacity: 0;
    }
  }
</style>
