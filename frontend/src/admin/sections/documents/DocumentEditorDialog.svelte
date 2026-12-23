<script lang="ts">
  import { tick, untrack } from "svelte";
  import { MediaQuery } from "svelte/reactivity";
  import { AdminButton } from "$components/patterns/admin/index.js";
  import Dialog from "$components/ui/dialog.svelte";
  import { ArrowLeft, Trash2 } from "$components/ui/icons.js";
  import {
    documentDraft,
    documentForm,
    documentFormErrors,
    freeSlug,
    type DocumentDraft,
    type DocumentFormErrors,
    type DocumentKind,
  } from "$lib/admin/documentForm.js";
  import type { HelpTopic } from "$lib/admin/helpLayout.js";
  import type { AdminDocument, DocumentEditor } from "$lib/admin/stores/documentsStore.svelte.js";
  import type { Translate } from "$lib/webapp/types.js";
  import ArticleForm from "./ArticleForm.svelte";
  import DocumentForm from "./DocumentForm.svelte";
  import DocumentKindChoice from "./DocumentKindChoice.svelte";
  import HelpIconPicker from "./HelpIconPicker.svelte";

  // One window for the choice and both forms. They share what was typed, so going back to
  // the choice, or moving a page between the help and the documents, loses nothing.
  let {
    at,
    t,
    editor,
    initialKind,
    documents,
    topics,
    routePrefix = "",
    saving = false,
    onclose,
    onsave,
    ondelete,
  }: {
    at: Translate;
    /** The customer's words, for the button as customers see it. */
    t: Translate;
    /** What to show; closed without it. */
    editor: DocumentEditor | null;
    /** The kind the choice starts on. */
    initialKind: DocumentKind;
    documents: AdminDocument[];
    topics: HelpTopic[];
    routePrefix?: string;
    saving?: boolean;
    onclose: () => void;
    /** `newTopic` has to exist before the document that names it is saved. */
    onsave: (draft: DocumentDraft, newTopic?: HelpTopic) => void | Promise<void>;
    ondelete: (document: AdminDocument) => void;
  } = $props();

  let step = $state<"choice" | DocumentKind>("choice");
  let form = $state(documentForm(null, []));
  let errors = $state<DocumentFormErrors>({});
  let detailsOpen = $state(false);
  let iconOpen = $state(false);
  let body = $state<HTMLElement | null>(null);
  const touch = new MediaQuery("(pointer: coarse)");

  const current = $derived(editor?.document ?? null);
  const savedKind = $derived<DocumentKind | null>(
    current ? (current.help ? "article" : "document") : null
  );
  const kind = $derived<DocumentKind>(step === "choice" ? initialKind : step);
  const taken = $derived(
    documents.map((document) => document.slug).filter((slug) => slug !== current?.slug)
  );
  const title = $derived(
    step === "choice"
      ? at("create_title")
      : step === "article"
        ? at(current ? "help_article_edit_title" : "help_article_new_title")
        : at(current ? "documents_edit_title" : "documents_create_title")
  );

  $effect(() => {
    if (!editor) return;
    const { document, topic, step: first } = editor;
    untrack(() => {
      form = documentForm(document, topics, topic);
      step = first;
      errors = {};
      detailsOpen = false;
      iconOpen = false;
    });
  });

  $effect(() => {
    if (!form.slugEdited) form.slug = freeSlug(form.title, kind, taken);
  });

  // A corrected field is quiet at once; a new complaint waits for the next attempt.
  $effect(() => {
    const now = documentFormErrors(form, kind, topics, taken);
    untrack(() => {
      const left = Object.entries(errors).filter(
        ([field, key]) => now[field as keyof DocumentFormErrors] === key
      );
      if (left.length !== Object.keys(errors).length) errors = Object.fromEntries(left);
    });
  });

  async function focusField(field: string) {
    await tick();
    const target = body?.querySelector<HTMLElement>(`[data-field="${field}"]`);
    target?.scrollIntoView({ block: "center" });
    target
      ?.querySelector<HTMLElement>("input, .ProseMirror, textarea")
      ?.focus({ preventScroll: true });
  }

  function open(next: DocumentKind) {
    step = next;
    errors = {};
    detailsOpen = false;
    // On a phone the keyboard would cover half of a form nobody has seen yet.
    if (!touch.current) void focusField("title");
  }
  $effect(() => {
    if (editor && editor.step !== "choice" && !editor.document) {
      untrack(() => {
        if (!touch.current) void focusField("title");
      });
    }
  });

  function save() {
    errors = documentFormErrors(form, kind, topics, taken);
    const [first] = ["title", "topic", "markdown", "linkLabel", "linkUrl", "slug"].filter(
      (field) => field in errors
    );
    if (first) {
      // In an article the address waits among the rarely needed fields.
      if (first === "slug") detailsOpen = true;
      void focusField(first);
      return;
    }
    const { draft, newTopic } = documentDraft(form, kind, topics);
    void onsave(draft, newTopic);
  }
</script>

{#snippet actions()}
  <div class="document-editor-footer">
    {#if current}
      {const saved = $derived(current)}
      <AdminButton
        class="document-editor-delete"
        variant="dangerSoft"
        disabled={saving}
        onclick={() => ondelete(saved)}
      >
        <Trash2 size={15} aria-hidden="true" />{at("delete", {}, "Delete")}
      </AdminButton>
    {:else}
      <AdminButton
        class="document-editor-back"
        variant="ghost"
        disabled={saving}
        onclick={() => (step = "choice")}
      >
        <ArrowLeft size={15} aria-hidden="true" />{at("back", {}, "Back")}
      </AdminButton>
    {/if}
    <AdminButton disabled={saving} onclick={onclose}>{at("cancel", {}, "Cancel")}</AdminButton>
    <AdminButton variant="primary" disabled={saving} onclick={save}>
      {at(saving ? "documents_saving" : "save", {}, saving ? "Saving…" : "Save")}
    </AdminButton>
  </div>
{/snippet}

<Dialog
  open={Boolean(editor) && !iconOpen}
  {title}
  closeLabel={at("close", {}, "Close")}
  focusOnOpen={step !== "choice" && (Boolean(current) || touch.current)}
  focusKey={step}
  mobileFullscreen={step !== "choice"}
  onclose={() => {
    if (!saving && !iconOpen) onclose();
  }}
  class={step === "choice"
    ? "admin-dialog admin-document-choice"
    : "admin-dialog admin-document-editor"}
  footer={step === "choice" ? undefined : actions}
>
  {#if step === "choice"}
    <DocumentKindChoice {at} initial={initialKind} onchoose={open} />
  {:else}
    <div class="document-editor-form" data-document-form={step} bind:this={body}>
      {#if savedKind && savedKind !== step}
        <p class="document-editor-note" role="status">
          {at(step === "article" ? "documents_move_to_help_note" : "help_move_to_documents_note")}
        </p>
      {/if}
      {#if step === "article"}
        <ArticleForm
          {at}
          {t}
          bind:form
          {errors}
          {topics}
          bind:detailsOpen
          {routePrefix}
          onpickicon={() => (iconOpen = true)}
          onmove={current ? () => open("document") : undefined}
        />
      {:else}
        <DocumentForm
          {at}
          bind:form
          {errors}
          bind:detailsOpen
          {routePrefix}
          onmove={current ? () => open("article") : undefined}
        />
      {/if}
    </div>
  {/if}
</Dialog>

<HelpIconPicker
  {at}
  bind:open={() => Boolean(editor) && iconOpen, (next) => (iconOpen = next)}
  bind:icon={form.newTopicIcon}
  topic={form.newTopic}
  onclosed={() => void focusField("topic")}
/>

<style>
  :global(.dialog-card.admin-document-choice) {
    width: min(620px, 100%);
  }
  /* On a phone the window is the whole screen (mobileFullscreen). */
  @media (min-width: 721px) {
    :global(.dialog-card.admin-document-editor) {
      width: min(720px, 100%);
      max-height: min(920px, var(--dialog-available-height));
    }
  }
  .document-editor-form {
    display: grid;
    gap: 20px;
    /* Focus rings of the fields are not cut by the scrolling edge. */
    padding: 2px 3px 8px;
  }
  .document-editor-form :global(.admin-select-trigger) {
    width: 100%;
    min-height: 44px;
  }
  .document-editor-form :global(.input) {
    min-height: 44px;
  }
  .document-editor-note {
    margin: 0;
    padding: 12px 14px;
    border: 1px solid color-mix(in srgb, var(--accent) 28%, transparent);
    border-radius: 10px;
    background: color-mix(in srgb, var(--accent) 8%, transparent);
    font-size: 13px;
    line-height: 1.45;
  }
  .document-editor-footer {
    display: flex;
    align-items: center;
    gap: 8px;
    padding-top: 14px;
    border-top: 1px solid var(--admin-border);
  }
  .document-editor-footer :global(.admin-btn) {
    min-height: 40px;
  }
  .document-editor-footer :global(.admin-btn:first-child) {
    margin-right: auto;
  }
  @media (max-width: 720px) {
    .document-editor-footer :global(.admin-btn) {
      min-height: 44px;
      padding-inline: 12px;
    }
  }
</style>
