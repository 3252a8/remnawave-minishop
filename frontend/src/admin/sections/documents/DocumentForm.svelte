<script lang="ts">
  import { AdminButton, AdminField, AdminSelect } from "$components/patterns/admin/index.js";
  import { Input } from "$components/ui/index.js";
  import type { DocumentForm, DocumentFormErrors } from "$lib/admin/documentForm.js";
  import type { Translate } from "$lib/webapp/types.js";
  import DocumentAddressField from "./DocumentAddressField.svelte";
  import DocumentPlaces from "./DocumentPlaces.svelte";
  import DocumentTextField from "./DocumentTextField.svelte";
  import EditorDetails from "./EditorDetails.svelte";

  let {
    at,
    form = $bindable(),
    errors,
    detailsOpen = $bindable(false),
    routePrefix = "",
    onmove,
  }: {
    at: Translate;
    form: DocumentForm;
    errors: DocumentFormErrors;
    detailsOpen?: boolean;
    routePrefix?: string;
    /** Turns a saved document into an article; a new one is not one yet. */
    onmove?: () => void;
  } = $props();

  const roles = $derived([
    { value: "none", label: at("documents_role_none") },
    { value: "privacy_policy", label: at("documents_role_privacy_policy") },
    { value: "user_agreement", label: at("documents_role_user_agreement") },
  ]);
</script>

<div data-field="title">
  <AdminField label={at("documents_title")} error={errors.title ? at(errors.title) : ""}>
    <Input
      bind:value={form.title}
      maxlength={160}
      autocomplete="off"
      placeholder={at("documents_title_placeholder")}
    />
  </AdminField>
</div>

<DocumentAddressField
  {at}
  bind:slug={form.slug}
  bind:edited={form.slugEdited}
  {routePrefix}
  error={errors.slug}
/>

<AdminField label={at("documents_role")} hint={at("documents_role_hint")}>
  <AdminSelect
    value={form.role}
    items={roles}
    ariaLabel={at("documents_role")}
    onValueChange={(value) => (form.role = value as DocumentForm["role"])}
  />
</AdminField>

<div class="document-list-place">
  <AdminField label={at("documents_group")} hint={at("documents_group_hint")}>
    <Input
      bind:value={form.groupTitle}
      maxlength={120}
      autocomplete="off"
      placeholder={at("documents_group_placeholder")}
    />
  </AdminField>
  <AdminField label={at("documents_order")} hint={at("documents_order_hint")}>
    <Input
      value={form.sortOrder}
      type="number"
      step="1"
      oninput={(event) => (form.sortOrder = (event.currentTarget as HTMLInputElement).value)}
    />
  </AdminField>
</div>

<DocumentPlaces {at} bind:settings={form.showInSettings} bind:sidebar={form.showInSidebar} />

<DocumentTextField {at} bind:value={form.markdown} placeholder={at("documents_text_placeholder")} />

{#if onmove}
  <EditorDetails label={at("documents_more")} bind:open={detailsOpen}>
    <div class="document-move">
      <AdminButton data-document-move disabled={form.role !== "none"} onclick={onmove}
        >{at("documents_move_to_help")}</AdminButton
      >
      <small
        >{at(
          form.role === "none" ? "documents_move_to_help_hint" : "documents_move_role_hint"
        )}</small
      >
    </div>
  </EditorDetails>
{/if}

<style>
  .document-list-place {
    display: grid;
    grid-template-columns: minmax(0, 2fr) minmax(0, 1fr);
    align-items: start;
    gap: 14px;
  }
  .document-move {
    display: grid;
    justify-items: start;
    gap: 6px;
  }
  small {
    color: var(--admin-muted);
    font-size: 12px;
    line-height: 1.4;
  }
  @media (max-width: 560px) {
    .document-list-place {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
