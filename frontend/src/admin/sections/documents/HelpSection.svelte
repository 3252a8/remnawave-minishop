<script lang="ts">
  import { tick } from "svelte";
  import { Sortable, Switch } from "$components/ui/index.js";
  import { LifeBuoy, Pencil, Plus, Sparkles, Trash2 } from "$components/ui/icons.js";
  import { AdminButton, AdminEmptyState } from "$components/patterns/admin/index.js";
  import { getDocumentsStore } from "$lib/admin/context.js";
  import { articleButtonLabel } from "$lib/admin/helpButton.js";
  import {
    helpGroups,
    helpRows,
    MAX_HELP_TOPICS,
    moveRow,
    nearestRow,
    nextRow,
    type HelpRow,
    type HelpTopic,
  } from "$lib/admin/helpLayout.js";
  import type { AdminDocument } from "$lib/admin/stores/documentsStore.svelte.js";
  import type { Translate } from "$lib/webapp/types.js";
  import HelpTopicIcon from "../../../webapp/support/HelpTopicIcon.svelte";
  import HelpTopicDialog from "./HelpTopicDialog.svelte";

  let {
    at,
    t,
    language,
  }: { at: Translate; /** The customer's words. */ t: Translate; language: string } = $props();

  const store = getDocumentsStore();
  const topics = $derived(store.helpTopics);
  const groups = $derived(helpGroups(topics, store.documents));
  const rows = $derived(helpRows(groups));
  let root = $state<HTMLElement | null>(null);
  let spoken = $state("");
  let topicDialog = $state<{ topic: HelpTopic | null } | null>(null);
  let topicSaving = $state(false);

  async function move(from: number, to: number) {
    const row = rows[from];
    const next = moveRow(groups, from, to);
    if (next === groups) return;
    void store.saveHelpGroups(next);
    if (row.kind === "topic") {
      spoken = at("help_topic_moved", {
        topic: row.topic.title,
        place: next.findIndex((group) => group.topic.id === row.topic.id) + 1,
        total: next.length,
      });
    } else {
      const group = next.find((item) => item.articles.includes(row.article));
      if (group) {
        spoken = at("help_article_moved", {
          article: row.article.title,
          topic: group.topic.title,
          place: group.articles.indexOf(row.article) + 1,
          total: group.articles.length,
        });
      }
    }
    // A row that changed its place in the page loses the focus: the next arrow needs it.
    await tick();
    root
      ?.querySelector<HTMLElement>(
        `.ui-sortable-item:has([data-help-row="${CSS.escape(row.key)}"]) > .ui-sortable-handle`
      )
      ?.focus();
  }

  async function saveTopic(topic: HelpTopic) {
    topicSaving = true;
    const saved = await store.saveHelpGroups(
      topics.some((item) => item.id === topic.id)
        ? groups.map((group) => (group.topic.id === topic.id ? { ...group, topic } : group))
        : [...groups, { topic, articles: [] }]
    );
    topicSaving = false;
    if (saved) topicDialog = null;
  }

  const removeTopic = (topic: HelpTopic) =>
    store.saveHelpGroups(groups.filter((group) => group.topic.id !== topic.id));

  function note(article: AdminDocument): string {
    if (!article.markdown.trim()) return at("help_no_text");
    const action = articleButtonLabel(t, article);
    return action ? at("help_action_value", { action }) : at("help_action_none");
  }

  const numbers = $derived(new Intl.NumberFormat(language));
  /** What customers answered; empty until the first answer. */
  function answers({ help }: AdminDocument): string {
    if (!help || (!help.helped && !help.wrote)) return "";
    return at("help_answers", {
      helped: numbers.format(help.helped),
      wrote: numbers.format(help.wrote),
    });
  }
</script>

{#snippet starters(large = false)}
  <AdminButton
    variant={large ? "default" : "ghost"}
    size={large ? "default" : "sm"}
    disabled={store.documentsSaving}
    title={at("help_starters_hint")}
    onclick={() => store.addHelpStarters(language)}
  >
    <Sparkles size={15} aria-hidden="true" />{at("help_starters_add")}
  </AdminButton>
{/snippet}

<div class="help-section" bind:this={root}>
  {#if !topics.length}
    <AdminEmptyState class="help-empty">
      <LifeBuoy size={24} aria-hidden="true" />
      <strong>{at("help_empty")}</strong>
      <p>{at("help_empty_hint")}</p>
      <div class="help-empty-actions">
        <AdminButton variant="primary" onclick={() => store.openCreateKind("article")}>
          <Plus size={15} aria-hidden="true" />{at("create_article_button")}
        </AdminButton>
        {@render starters(true)}
      </div>
      <p>{at("help_starters_hint")}</p>
    </AdminEmptyState>
  {:else}
    <Sortable
      items={rows}
      getKey={(row: HelpRow) => row.key}
      handleLabel={(row: HelpRow) =>
        row.kind === "topic"
          ? at("help_topic_drag", { topic: row.topic.title })
          : at("help_article_drag", { article: row.article.title })}
      snap={(from: number, to: number) => nearestRow(rows, from, to)}
      step={(index: number, direction: 1 | -1) => nextRow(rows, index, direction)}
      onReorder={(from: number, to: number) => void move(from, to)}
      class="help-item"
      containerClass="help-items"
    >
      {#snippet children(row: HelpRow)}
        {#if row.kind === "topic"}
          <div class={["help-topic-row", { "is-last": !row.count }]} data-help-row={row.key}>
            <span class="help-topic-icon"><HelpTopicIcon icon={row.topic.icon} size={18} /></span>
            <h3>
              {row.topic.title}
              {#if !row.count}<small>{at("help_topic_empty")}</small>{/if}
            </h3>
            {#if !row.count}
              <AdminButton
                size="icon"
                variant="ghost"
                aria-label={at("help_topic_remove", { topic: row.topic.title })}
                title={at("help_topic_remove", { topic: row.topic.title })}
                onclick={() => void removeTopic(row.topic)}
              >
                <Trash2 size={16} />
              </AdminButton>
            {/if}
            <AdminButton
              size="icon"
              variant="ghost"
              data-help-topic-add={row.topic.id}
              aria-label={at("help_article_add", { topic: row.topic.title })}
              title={at("help_article_add", { topic: row.topic.title })}
              onclick={() => store.openCreateKind("article", row.topic.id)}
            >
              <Plus size={17} />
            </AdminButton>
            <AdminButton
              size="icon"
              variant="ghost"
              aria-label={at("help_topic_edit", { topic: row.topic.title })}
              title={at("help_topic_edit", { topic: row.topic.title })}
              onclick={() => (topicDialog = { topic: row.topic })}
            >
              <Pencil size={16} />
            </AdminButton>
          </div>
        {:else}
          {const enabled = $derived(Boolean(row.article.help?.enabled))}
          <div
            class={["help-article-row", { "is-last": row.last, "is-hidden": !enabled }]}
            data-help-row={row.key}
          >
            <span class="help-article-name">
              <strong>{row.article.title}</strong>
              <small>
                {note(row.article)}
                {#if answers(row.article)}
                  <span class="help-article-answers">{answers(row.article)}</span>
                {/if}
              </small>
            </span>
            <span class="help-article-state" aria-hidden="true"
              >{at(enabled ? "help_visible" : "help_hidden")}</span
            >
            <Switch.Root
              checked={enabled}
              onCheckedChange={(checked) => void store.switchHelpArticle(row.article, checked)}
              aria-label={at("help_switch", { article: row.article.title })}
              class="admin-switch-root"
            >
              <Switch.Thumb class="admin-switch-thumb" />
            </Switch.Root>
            <AdminButton
              size="icon"
              variant="ghost"
              aria-label={at("help_article_edit", { article: row.article.title })}
              title={at("help_article_edit", { article: row.article.title })}
              onclick={() => store.openEditDocument(row.article)}
            >
              <Pencil size={16} />
            </AdminButton>
          </div>
        {/if}
      {/snippet}
    </Sortable>
    <div class="help-section-actions">
      <AdminButton
        variant="ghost"
        size="sm"
        disabled={topics.length >= MAX_HELP_TOPICS}
        title={topics.length >= MAX_HELP_TOPICS ? at("help_topic_limit") : undefined}
        onclick={() => (topicDialog = { topic: null })}
      >
        <Plus size={15} aria-hidden="true" />{at("help_topic_add")}
      </AdminButton>
      {@render starters()}
    </div>
  {/if}
  <p class="sr-only" aria-live="polite">{spoken}</p>
</div>

<HelpTopicDialog
  {at}
  open={Boolean(topicDialog)}
  topic={topicDialog?.topic}
  {topics}
  saving={topicSaving}
  onclose={() => (topicDialog = null)}
  onsave={saveTopic}
/>

<style>
  .help-section {
    display: grid;
    gap: 12px;
    min-width: 0;
  }
  .help-section :global(.help-empty) {
    min-height: 260px;
  }
  .help-empty-actions,
  .help-section-actions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }
  .help-empty-actions {
    justify-content: center;
    margin-block: 6px;
  }
  .help-section :global(.help-items) {
    gap: 0;
  }
  /* One list for the order, a card for every topic: a heading opens it, its last row
     closes it. */
  .help-section :global(.help-item) {
    display: flex;
    align-items: stretch;
    border: 1px solid var(--admin-border);
    border-bottom-width: 0;
    border-radius: 0;
    background: var(--admin-surface);
  }
  .help-section :global(.help-item:has(> .help-topic-row)) {
    border-radius: 10px 10px 0 0;
  }
  .help-section :global(.help-item:has(> .help-topic-row):not(:first-child)) {
    margin-top: 12px;
  }
  .help-section :global(.help-item:has(> .is-last)) {
    border-bottom-width: 1px;
    border-radius: 0 0 10px 10px;
  }
  .help-section :global(.help-item:has(> .help-topic-row.is-last)) {
    border-radius: 10px;
  }
  .help-section :global(.help-item > .ui-sortable-handle) {
    flex: none;
    align-self: center;
    width: 32px;
    height: 40px;
    margin-inline: 4px;
  }
  .help-topic-row,
  .help-article-row {
    display: flex;
    flex: 1;
    align-items: center;
    gap: 10px;
    min-width: 0;
    min-height: 52px;
    padding: 6px 12px 6px 0;
  }
  .help-article-row {
    gap: 12px;
    min-height: 58px;
  }
  .help-topic-icon {
    display: flex;
    color: var(--accent-readable, var(--accent));
  }
  h3 {
    flex: 1;
    min-width: 0;
    margin: 0;
    color: var(--admin-text);
    font-size: 14px;
    font-weight: 700;
    overflow-wrap: anywhere;
  }
  small {
    display: block;
    margin-top: 2px;
    color: var(--admin-muted);
    font-size: 12px;
    font-weight: 400;
    line-height: 1.35;
  }
  .help-article-name {
    flex: 1;
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .help-article-name strong {
    font-size: 14px;
    font-weight: 600;
    line-height: 1.3;
  }
  /* The counts keep together and go to a line of their own where the note is long. */
  .help-article-name small {
    display: flex;
    flex-wrap: wrap;
    column-gap: 14px;
  }
  .help-article-answers {
    font-variant-numeric: tabular-nums;
  }
  .is-hidden .help-article-name strong {
    color: var(--admin-muted);
  }
  .help-article-state {
    flex: none;
    color: var(--admin-muted);
    font-size: 12px;
    font-weight: 600;
  }
  @media (max-width: 560px) {
    .help-article-row {
      gap: 8px;
      padding-right: 6px;
    }
    /* The switch says it itself, and the name needs the room. */
    .help-article-state {
      display: none;
    }
  }
</style>
