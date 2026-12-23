<script lang="ts">
  import { AdminField, AdminSelect } from "$components/patterns/admin/index.js";
  import { Input } from "$components/ui/index.js";
  import { HELP_ACTIONS, type HelpAction, type HelpTopic } from "$lib/admin/helpLayout.js";
  import type { Translate } from "$lib/webapp/types.js";

  // The place of an article in the help: its topic, chosen or named here, and its button.
  let {
    at,
    topics,
    topic = $bindable(""),
    newTopicTitle = $bindable(""),
    action = $bindable("none"),
  }: {
    at: Translate;
    topics: HelpTopic[];
    /** The chosen topic; empty stands for a new one named in `newTopicTitle`. */
    topic?: string;
    newTopicTitle?: string;
    action?: HelpAction;
  } = $props();

  const NEW_TOPIC = "+";
  const topicItems = $derived([
    ...topics.map((item) => ({ value: item.id, label: item.title })),
    { value: NEW_TOPIC, label: at("help_topic_add_option") },
  ]);
  const actionItems = $derived(
    HELP_ACTIONS.map((value) => ({ value, label: at(`help_action_${value}`) }))
  );
</script>

<div class="document-help-fields">
  <AdminField label={at("help_topic")}>
    <AdminSelect
      value={topic || NEW_TOPIC}
      items={topicItems}
      ariaLabel={at("help_topic")}
      onValueChange={(value) => (topic = value === NEW_TOPIC ? "" : value)}
    />
  </AdminField>
  <AdminField label={at("help_action")} hint={at("help_action_hint")}>
    <AdminSelect
      value={action}
      items={actionItems}
      ariaLabel={at("help_action")}
      onValueChange={(value) => (action = value as HelpAction)}
    />
  </AdminField>
  {#if !topic}
    <AdminField label={at("help_topic_name")}>
      <Input
        bind:value={newTopicTitle}
        maxlength={80}
        autocomplete="off"
        placeholder={at("help_topic_name_placeholder")}
      />
    </AdminField>
  {/if}
</div>

<style>
  .document-help-fields {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    align-items: start;
    gap: 14px;
    padding: 14px;
    border: 1px solid color-mix(in srgb, var(--accent) 28%, transparent);
    border-radius: 10px;
    background: var(--admin-surface-2);
  }
  .document-help-fields :global(.admin-select-trigger) {
    min-height: 46px;
  }
  @media (max-width: 640px) {
    .document-help-fields {
      grid-template-columns: 1fr;
    }
  }
</style>
