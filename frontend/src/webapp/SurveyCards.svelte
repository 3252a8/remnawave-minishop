<script lang="ts">
  import { onMount, tick } from "svelte";
  import Button from "$components/ui/button.svelte";
  import HomeAnnouncement from "./HomeAnnouncement.svelte";
  import SurveyCompletionDialog from "./SurveyCompletionDialog.svelte";
  import SurveyRewardBadge from "./SurveyRewardBadge.svelte";
  import { unwrap, type ApiClient } from "$lib/webapp/publicApi";
  import {
    creditedSurveyBalance,
    answerSurvey,
    surveyLink,
    surveyReward,
    type UserSurvey,
  } from "$lib/webapp/userSurvey";
  import { refreshSurveyBalance } from "$lib/webapp/surveyBalance";
  import type { Translate } from "$lib/webapp/types";
  let {
    api,
    t,
    language,
    routePrefix = "",
  }: { api: ApiClient["api"]; t: Translate; language: string; routePrefix?: string } = $props();
  let items = $state<UserSurvey[]>([]);
  let busy = $state<number | null>(null);
  let failed = $state<number | null>(null);
  let completed = $state<UserSurvey | null>(null);
  onMount(() => {
    const abort = new AbortController();
    void api("/surveys", { signal: abort.signal })
      .then((reply) => {
        if (!abort.signal.aborted) items = unwrap(reply).surveys;
      })
      .catch(() => {});
    return () => abort.abort();
  });
  async function answer(item: UserSurvey, choice: number) {
    if (busy !== null) return;
    busy = item.id;
    failed = null;
    try {
      const updated = await answerSurvey(api, item, choice);
      items = items.map((row) => (row.id === item.id ? updated : row));
      if (updated.choice != null) completed = updated;
      await refreshSurveyBalance(api, updated);
    } catch {
      failed = item.id;
    } finally {
      busy = null;
    }
  }
  async function closeCompletion() {
    const id = completed?.id;
    completed = null;
    await tick();
    document
      .querySelector<HTMLElement>('[data-survey-id="' + id + '"] [role="status"]')
      ?.focus({ preventScroll: true });
  }
</script>

{#each items as item (item.id)}
  {@const long = item.questions.length > 1}
  <div class="survey-card" data-survey-id={item.id}>
    <HomeAnnouncement title={item.question} {...item.appearance}>
      {#if long && item.choice == null}<SurveyRewardBadge reward={surveyReward(item, t)} />{/if}
      {#snippet below()}
        {#if item.choice == null && long}
          <div class="long-action">
            <span
              >{t("wa_survey_answers_count", {
                answered: item.progress?.length ?? 0,
                total: item.questions.length,
              })}</span
            >
            <Button
              type="button"
              variant="secondary"
              onclick={() => window.location.assign(surveyLink(routePrefix, item.id))}
            >
              {t(item.progress?.length ? "wa_survey_continue" : "wa_survey_start")}
            </Button>
          </div>
        {:else if item.choice == null}
          <div class="survey-answers">
            {#each item.options as option, index (option)}
              <Button
                variant="outline"
                type="button"
                disabled={busy !== null}
                onclick={() => answer(item, index)}>{option}</Button
              >
            {/each}
            <SurveyRewardBadge reward={surveyReward(item, t)} fullWidth />
          </div>
        {:else}
          {@const balance = creditedSurveyBalance(item, t)}
          <p role="status" tabindex="-1"
            >{long
              ? t("wa_survey_completed")
              : t("wa_survey_answered", { answer: item.options[item.choice] })}</p
          >
          {#if balance}<p>{balance}</p>{/if}
          {#if item.promo_code}<strong>{t("wa_survey_promo", { code: item.promo_code })}</strong
            >{/if}
        {/if}
        {#if failed === item.id}<p role="alert">{t("wa_survey_unavailable")}</p>{/if}
      {/snippet}
    </HomeAnnouncement>
  </div>
{/each}

{#if completed}
  <SurveyCompletionDialog survey={completed} {t} {language} onclose={closeCompletion} />
{/if}

<style>
  .survey-card {
    margin-block-end: 0.75rem;
  }
  .survey-answers {
    display: grid;
    gap: 8px;
  }
  .long-action {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
  }
  .long-action span,
  p {
    font-size: 0.875rem;
    color: var(--muted);
  }
  .survey-answers :global(button) {
    min-width: 0;
    width: 100%;
    justify-content: flex-start;
    text-align: start;
    white-space: normal;
    overflow-wrap: anywhere;
  }
  p + p,
  p[role="alert"] {
    margin: 0.5rem 0 0;
  }
  p[role="status"] {
    margin: 0;
  }
</style>
