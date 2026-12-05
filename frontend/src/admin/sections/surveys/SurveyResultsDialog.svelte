<script lang="ts">
  import { AdminButton } from "$components/patterns/admin/index.js";
  import type { TranslateFn } from "$components/patterns/admin/types";
  import Dialog from "$components/ui/dialog.svelte";
  import { fmtPercent } from "$lib/admin/format.js";

  type Question = { question: string; options: string[] };
  type Props = {
    at: TranslateFn;
    title: string;
    questions: Question[];
    results: number[][];
    votes: number;
    sent: number | null;
    closed: boolean;
    busy: boolean;
    onclose: () => void;
    onclosesurvey: () => void;
  };
  let { at, title, questions, results, votes, sent, closed, busy, onclose, onclosesurvey }: Props =
    $props();

  const rows = $derived(
    questions.map((question, index) => {
      const counts = question.options.map((_, option) => results[index]?.[option] ?? 0);
      const total = counts.reduce((sum, count) => sum + count, 0);
      return {
        question: question.question,
        total,
        options: question.options.map((label, option) => ({
          label,
          count: counts[option],
          share: total ? counts[option] / total : 0,
        })),
      };
    })
  );
</script>

{#snippet finish()}
  <div class="survey-results-actions">
    <AdminButton variant="dangerSoft" disabled={busy} onclick={onclosesurvey}
      >{at("survey_close")}</AdminButton
    >
  </div>
{/snippet}

<!-- A closed survey has nothing left to do, so the dialog has no footer then. -->
<Dialog
  open
  portal
  class="admin-dialog survey-results-dialog"
  {title}
  description={sent === null
    ? at("survey_answers_count", { count: votes })
    : at("survey_participation", { votes, audience: sent }) +
      (sent ? ` · ${fmtPercent(votes / sent)}` : "")}
  closeLabel={at("close")}
  footer={closed ? undefined : finish}
  {onclose}
>
  <div class="survey-results">
    {#each rows as row, index (index)}
      <section class="survey-results-question">
        {#if rows.length > 1}
          <!-- A single question is already the dialog title. -->
          <header>
            <strong>{row.question}</strong>
            <span>{at("survey_answers_count", { count: row.total })}</span>
          </header>
        {/if}
        {#each row.options as option, optionIndex (optionIndex)}
          <div class="survey-results-option">
            <span class="survey-results-label">{option.label}</span>
            <span class="survey-results-number"
              ><strong>{option.count}</strong><span>{fmtPercent(option.share)}</span></span
            >
            <span class="survey-results-track" aria-hidden="true"
              ><span style:width={`${option.share * 100}%`}></span></span
            >
          </div>
        {/each}
      </section>
    {/each}
  </div>
</Dialog>

<style>
  .survey-results {
    display: grid;
    gap: 16px;
    min-width: 0;
    font-size: 13px;
  }
  .survey-results-question {
    display: grid;
    gap: 8px;
    min-width: 0;
  }
  .survey-results-question + .survey-results-question {
    padding-top: 16px;
    border-top: 1px solid var(--admin-border);
  }
  .survey-results-question header {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    justify-content: space-between;
    gap: 4px 12px;
  }
  .survey-results-question header strong {
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .survey-results-question header span {
    color: var(--admin-muted);
    font-size: 12px;
    font-variant-numeric: tabular-nums;
  }
  .survey-results-option {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: center;
    gap: 6px 10px;
    padding: 8px 10px;
    border: 1px solid var(--admin-border);
    border-radius: 10px;
  }
  .survey-results-label {
    min-width: 0;
    overflow-wrap: anywhere;
  }
  .survey-results-number {
    display: flex;
    align-items: baseline;
    gap: 8px;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
  .survey-results-number strong {
    font-size: 15px;
    font-weight: 700;
  }
  .survey-results-number > span {
    min-width: 4ch;
    color: var(--admin-muted);
    font-size: 11px;
    text-align: right;
  }
  .survey-results-track {
    grid-column: 1 / -1;
    height: 3px;
    overflow: hidden;
    border-radius: 999px;
    background: color-mix(in srgb, var(--admin-muted) 15%, transparent);
  }
  .survey-results-track > span {
    display: block;
    height: 100%;
    border-radius: inherit;
    background: var(--accent);
  }
  .survey-results-actions {
    display: flex;
    flex-wrap: wrap;
    justify-content: flex-end;
    gap: 8px;
  }
</style>
