<script lang="ts">
  import { onMount } from "svelte";
  import Button from "$components/ui/button.svelte";
  import HomeAnnouncement from "./HomeAnnouncement.svelte";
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
    routePrefix = "",
  }: { api: ApiClient["api"]; t: Translate; routePrefix?: string } = $props();
  let items = $state<UserSurvey[]>([]);
  let busy = $state<number | null>(null);
  let failed = $state<number | null>(null);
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
      await refreshSurveyBalance(api, updated);
      items = items.map((row) => (row.id === item.id ? updated : row));
    } catch {
      failed = item.id;
    } finally {
      busy = null;
    }
  }
</script>

{#each items as item (item.id)}
  {@const long = item.questions.length > 1}
  <div class="survey-card" data-survey-id={item.id}>
    <HomeAnnouncement
      title={item.question}
      {...item.appearance}
      period={item.choice == null ? surveyReward(item, t) : ""}
    >
      {#if item.choice == null}
        {#if long}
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
        {:else}
          <div class="survey-answers">
            {#each item.options as option, index (option)}
              <Button
                variant="outline"
                type="button"
                disabled={busy !== null}
                onclick={() => answer(item, index)}>{option}</Button
              >
            {/each}
          </div>
        {/if}
        {#if failed === item.id}<p role="alert">{t("wa_survey_unavailable")}</p>{/if}
      {:else}
        <p role="status"
          >{long
            ? t("wa_survey_completed")
            : t("wa_survey_answered", { answer: item.options[item.choice] })}</p
        >
        {#if creditedSurveyBalance(item, t)}<p>{creditedSurveyBalance(item, t)}</p>{/if}
        {#if item.promo_code}<strong>{t("wa_survey_promo", { code: item.promo_code })}</strong>{/if}
      {/if}
    </HomeAnnouncement>
  </div>
{/each}

<style>
  .survey-card {
    margin-block-end: 0.75rem;
  }
  .survey-answers,
  .long-action {
    display: flex;
    gap: 0.5rem;
    flex-wrap: wrap;
    align-items: center;
    margin-top: 0.65rem;
  }
  .long-action {
    justify-content: space-between;
  }
  .long-action span,
  p {
    font-size: 0.875rem;
    color: var(--muted);
  }
  .survey-answers :global(button) {
    max-width: 100%;
    white-space: normal;
    overflow-wrap: anywhere;
  }
  p {
    margin: 0.5rem 0 0;
  }
</style>
