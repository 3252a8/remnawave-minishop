<script lang="ts">
  import { AdminButton, AdminSelect } from "$components/patterns/admin/index.js";
  import type { TranslateFn } from "$components/patterns/admin/types";
  import { Plus, Trash2 } from "$components/ui/icons.js";

  type Props = {
    at: TranslateFn;
    value: number | null;
    surveys: { id: number; question: string }[];
    error: boolean;
    disabled?: boolean;
    onchange: (value: number | null) => void;
    onload: () => void;
  };
  let { at, value, surveys, error, disabled = false, onchange, onload }: Props = $props();
  let choosing = $state(false);
</script>

<div class="admin-field-label">
  <span>{at("survey_attachment_label")}</span>
  <small class="admin-muted">{at("survey_attachment_hint")}</small>
  {#if choosing || value}
    <div class="survey-attachment">
      <AdminSelect
        value={String(value ?? "")}
        items={[
          { value: "", label: at("survey_no_attachment") },
          ...surveys.map((survey) => ({ value: String(survey.id), label: survey.question })),
        ]}
        ariaLabel={at("survey_attach")}
        {disabled}
        onOpen={onload}
        onValueChange={(next) => onchange(Number(next) || null)}
      />
      <AdminButton
        size="icon"
        variant="ghost"
        aria-label={at("survey_detach")}
        {disabled}
        onclick={() => {
          onchange(null);
          choosing = false;
        }}><Trash2 size={16} /></AdminButton
      >
    </div>
  {:else}
    <div>
      <AdminButton
        variant="ghost"
        controlSize="md"
        {disabled}
        onclick={() => {
          choosing = true;
          onload();
        }}><Plus size={16} />{at("survey_attach")}</AdminButton
      >
    </div>
  {/if}
  {#if choosing && error}<small class="survey-attachment-error" role="alert"
      >{at("survey_error")}</small
    >{/if}
</div>

<style>
  .survey-attachment {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: center;
    gap: 6px;
    max-width: 560px;
    min-width: 0;
  }
  .survey-attachment-error {
    color: var(--danger);
  }
</style>
