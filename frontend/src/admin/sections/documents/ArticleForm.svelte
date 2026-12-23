<script lang="ts">
  import { AdminButton, AdminField, AdminSelect } from "$components/patterns/admin/index.js";
  import { Input, Switch } from "$components/ui/index.js";
  import type { DocumentForm, DocumentFormErrors } from "$lib/admin/documentForm.js";
  import type { HelpTopic } from "$lib/admin/helpLayout.js";
  import type { Translate } from "$lib/webapp/types.js";
  import HelpTopicIcon from "../../../webapp/support/HelpTopicIcon.svelte";
  import ArticleButtonField from "./ArticleButtonField.svelte";
  import DocumentAddressField from "./DocumentAddressField.svelte";
  import DocumentPlaces from "./DocumentPlaces.svelte";
  import DocumentTextField from "./DocumentTextField.svelte";
  import EditorDetails from "./EditorDetails.svelte";

  let {
    at,
    t,
    form = $bindable(),
    errors,
    topics,
    detailsOpen = $bindable(false),
    routePrefix = "",
    onpickicon,
    onmove,
  }: {
    at: Translate;
    t: Translate;
    form: DocumentForm;
    errors: DocumentFormErrors;
    topics: HelpTopic[];
    detailsOpen?: boolean;
    routePrefix?: string;
    /** Opens the choice of an icon for a new topic. */
    onpickicon: () => void;
    /** Turns a saved article into a document; a new one is not one yet. */
    onmove?: () => void;
  } = $props();

  const NEW_TOPIC = "+";
  const topicItems = $derived([
    ...topics.map((topic) => ({ value: topic.id, label: topic.title })),
    { value: NEW_TOPIC, label: at("help_topic_add_option") },
  ]);
</script>

<div data-field="title">
  <AdminField label={at("help_question")} error={errors.title ? at(errors.title) : ""}>
    <Input
      bind:value={form.title}
      maxlength={160}
      autocomplete="off"
      placeholder={at("help_question_placeholder")}
    />
  </AdminField>
</div>

<div class="article-topic" data-field="topic">
  {#if topics.length}
    <AdminField label={at("help_topic")}>
      <AdminSelect
        value={form.topic || NEW_TOPIC}
        items={topicItems}
        ariaLabel={at("help_topic")}
        onValueChange={(value) => (form.topic = value === NEW_TOPIC ? "" : value)}
      />
    </AdminField>
  {/if}
  {#if !form.topic}
    <AdminField
      label={at(topics.length ? "help_topic_name" : "help_topic")}
      error={errors.topic ? at(errors.topic) : ""}
    >
      <div class="article-new-topic">
        <Input
          bind:value={form.newTopic}
          maxlength={80}
          autocomplete="off"
          placeholder={at("help_topic_name_placeholder")}
        />
        <AdminButton
          data-topic-icon={form.newTopicIcon}
          aria-label={at("help_topic_icon_change")}
          onclick={onpickicon}
        >
          <HelpTopicIcon icon={form.newTopicIcon} size={18} />
          {at("help_topic_icon")}
        </AdminButton>
      </div>
    </AdminField>
  {/if}
</div>

<DocumentTextField
  {at}
  bind:value={form.markdown}
  placeholder={at("help_text_placeholder")}
  error={errors.markdown}
/>

<ArticleButtonField {at} {t} bind:form {errors} />

<div class="article-shown">
  <span>
    <strong>{at("help_shown")}</strong>
    <small>{at(form.shown ? "help_shown_on_hint" : "help_shown_off_hint")}</small>
  </span>
  <Switch.Root bind:checked={form.shown} aria-label={at("help_shown")} class="admin-switch-root">
    <Switch.Thumb class="admin-switch-thumb" />
  </Switch.Root>
</div>

<EditorDetails label={at("documents_more")} bind:open={detailsOpen}>
  <DocumentAddressField
    {at}
    bind:slug={form.slug}
    bind:edited={form.slugEdited}
    {routePrefix}
    error={errors.slug}
  />
  <DocumentPlaces {at} bind:settings={form.showInSettings} bind:sidebar={form.showInSidebar} />
  {#if onmove}
    <div class="document-move">
      <AdminButton data-document-move onclick={onmove}>{at("help_move_to_documents")}</AdminButton>
      <small>{at("help_move_to_documents_hint")}</small>
    </div>
  {/if}
</EditorDetails>

<style>
  .article-topic {
    display: grid;
    gap: 12px;
  }
  .article-new-topic {
    display: flex;
    gap: 8px;
  }
  /* As tall as the field beside it. */
  .article-new-topic :global(.admin-btn) {
    flex: none;
    height: auto;
    min-height: 0;
  }
  .article-shown {
    display: flex;
    align-items: center;
    gap: 16px;
    min-height: 48px;
  }
  .article-shown > span {
    display: grid;
    flex: 1;
    gap: 2px;
  }
  .article-shown strong {
    font-size: 14px;
    font-weight: 600;
  }
  small {
    color: var(--admin-muted);
    font-size: 12px;
    line-height: 1.4;
  }
  .document-move {
    display: grid;
    justify-items: start;
    gap: 6px;
  }
</style>
