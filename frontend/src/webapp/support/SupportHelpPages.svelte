<script lang="ts">
  import ScreenBackLink from "$components/patterns/webapp/ScreenBackLink.svelte";
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import Skeleton from "$components/ui/skeleton.svelte";
  import { MessageSquarePlus } from "$components/ui/icons.js";
  import type { SupportView } from "$lib/webapp/routes.js";
  import {
    topicArticles,
    topicOf,
    type HelpActions,
    type HelpArticle,
    type SupportHelp,
  } from "$lib/webapp/supportHelp.js";
  import type { Translate } from "$lib/webapp/types.js";
  import HelpArticleRows from "./HelpArticleRows.svelte";
  import HelpArticleView from "./HelpArticleView.svelte";
  import HelpMissing from "./HelpMissing.svelte";

  // On a phone a topic and an article take the whole section, each with its way back.
  let {
    help,
    view,
    actions = {},
    t,
    onarticle,
    onback,
    onwrite,
    onwriteplain,
    onhome,
  }: {
    help: SupportHelp | null;
    view: Extract<SupportView, { name: "topic" | "article" }>;
    actions?: HelpActions;
    t: Translate;
    onarticle: (article: HelpArticle) => void;
    onback: (parent?: SupportView) => void;
    onwrite: (article: HelpArticle) => void;
    onwriteplain: () => void;
    onhome: () => void;
  } = $props();

  const article = $derived(
    view.name === "article" ? help?.articles.find((item) => item.slug === view.slug) : undefined
  );
  const topic = $derived(
    view.name === "topic"
      ? help?.topics.find((item) => item.id === view.id)
      : help && article
        ? topicOf(help, article)
        : undefined
  );
  const parent = $derived<SupportView>(
    view.name === "article" && topic ? { name: "topic", id: topic.id } : { name: "home" }
  );
</script>

<header class="help-page-header">
  <ScreenBackLink label={t("wa_back")} onclick={() => onback(parent)} />
  <h1>{topic?.title ?? t("wa_help_title")}</h1>
</header>

{#if !help}
  <Card aria-busy="true">
    <div class="help-page-loading" role="status" aria-label={t("wa_loading")}>
      <Skeleton width="70%" height="22px" />
      <Skeleton width="92%" height="16px" />
      <Skeleton width="84%" height="16px" />
      <Skeleton width="60%" height="16px" />
    </div>
  </Card>
{:else if view.name === "article" && article}
  <HelpArticleView {article} {actions} {t} onwrite={() => onwrite(article)} {onhome} />
{:else if view.name === "topic" && topic}
  <HelpArticleRows articles={topicArticles(help, topic.id)} {help} onopen={onarticle} />
  <Card>
    <div class="help-page-ask">
      <p>{t("wa_help_no_answer")}</p>
      <Button variant="secondary" onclick={onwriteplain}>
        <MessageSquarePlus size={17} aria-hidden="true" />
        {t("wa_help_write")}
      </Button>
    </div>
  </Card>
{:else}
  <Card><HelpMissing {t} {onhome} /></Card>
{/if}

<style>
  .help-page-header {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    align-items: center;
    gap: 12px;
  }
  h1 {
    margin: 0;
    font-size: 18px;
    line-height: 1.25;
    overflow-wrap: anywhere;
  }
  .help-page-loading,
  .help-page-ask {
    display: grid;
    gap: 12px;
  }
  .help-page-loading {
    min-height: 220px;
    align-content: start;
  }
  .help-page-ask {
    gap: 10px;
  }
  .help-page-ask p {
    margin: 0;
    font-size: 14px;
  }
</style>
