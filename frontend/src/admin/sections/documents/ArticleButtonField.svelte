<script lang="ts">
  import { AdminField, AdminSelect } from "$components/patterns/admin/index.js";
  import { Button, Input } from "$components/ui/index.js";
  import type { DocumentForm, DocumentFormErrors } from "$lib/admin/documentForm.js";
  import { helpButtonLabel } from "$lib/admin/helpButton.js";
  import { HELP_ACTIONS, type HelpAction } from "$lib/admin/helpLayout.js";
  import type { Translate } from "$lib/webapp/types.js";

  // The button is shown under the text where the customer meets it, and next to its
  // choice stands who will see it: a missing button is not a mistake then.
  let {
    at,
    t,
    form = $bindable(),
    errors,
  }: {
    at: Translate;
    /** The customer's own words, a shop's translations included. */
    t: Translate;
    form: DocumentForm;
    errors: DocumentFormErrors;
  } = $props();

  const label = $derived(
    form.action === "link" && !form.linkLabel.trim()
      ? at("help_link_label_placeholder")
      : helpButtonLabel(t, form.action, form.linkLabel)
  );
  const items = $derived(
    HELP_ACTIONS.map((action) => ({
      value: action,
      label:
        action === "none"
          ? at("help_action_none")
          : action === "link"
            ? at("help_action_link")
            : helpButtonLabel(t, action),
    }))
  );
</script>

{#if label}
  <div class="article-button-preview" data-help-button-preview>
    <small>{at("help_action_preview")}</small>
    <!-- A picture of the button: it neither takes the focus nor does anything here. -->
    <div inert><Button class="wide">{label}</Button></div>
  </div>
{/if}
<AdminField label={at("help_action")} hint={at(`help_action_hint_${form.action}`)}>
  <AdminSelect
    value={form.action}
    {items}
    ariaLabel={at("help_action")}
    onValueChange={(value) => (form.action = value as HelpAction)}
  />
</AdminField>
{#if form.action === "link"}
  <div class="article-button-link">
    <div data-field="linkLabel">
      <AdminField
        label={at("help_link_label")}
        error={errors.linkLabel ? at(errors.linkLabel) : ""}
      >
        <Input
          bind:value={form.linkLabel}
          maxlength={64}
          autocomplete="off"
          placeholder={at("help_link_label_placeholder")}
        />
      </AdminField>
    </div>
    <div data-field="linkUrl">
      <AdminField
        label={at("help_link_url")}
        hint={at("help_link_url_hint")}
        error={errors.linkUrl ? at(errors.linkUrl) : ""}
      >
        <Input
          bind:value={form.linkUrl}
          type="url"
          maxlength={2048}
          autocomplete="off"
          placeholder="https://"
        />
      </AdminField>
    </div>
  </div>
{/if}

<style>
  .article-button-preview {
    display: grid;
    gap: 6px;
  }
  .article-button-preview small {
    color: var(--admin-muted);
    font-size: 12px;
  }
  .article-button-link {
    display: grid;
    gap: 14px;
  }
</style>
