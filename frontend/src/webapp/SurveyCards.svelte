<script lang="ts">
  import { onMount, tick, untrack } from "svelte";
  import Button from "$components/ui/button.svelte";
  import type { HomeBannerDismissals } from "$lib/webapp/homeBannerDismissals.svelte";
  import HomeAnnouncement from "./HomeAnnouncement.svelte";
  import HomeBannerClose from "./HomeBannerClose.svelte";
  import SurveyCompletionDialog from "./SurveyCompletionDialog.svelte";
  import SurveyRewardBadge from "./SurveyRewardBadge.svelte";
  import { unwrap, type ApiClient } from "$lib/webapp/publicApi";
  import {
    answerSurvey,
    completedSurveyReward,
    isSurveyClosed,
    surveyLink,
    surveyReward,
    type UserSurvey,
  } from "$lib/webapp/userSurvey";
  import { refreshSurveyBalance } from "$lib/webapp/surveyBalance";
  import {
    cachedHomeItems,
    cacheHomeSurveys,
    homeFeed,
    updateHomeSurvey,
  } from "$lib/webapp/homeFeedCache";
  import { unitPluralBucket } from "$lib/webapp/plurals";
  import type { Translate, VoidAction } from "$lib/webapp/types";
  let {
    api,
    account = "",
    t,
    language,
    routePrefix = "",
    dismissals,
    onclosed,
  }: {
    api: ApiClient["api"];
    /** Keeps the surveys between visits to home (homeFeedCache.ts). */
    account?: string;
    t: Translate;
    language: string;
    routePrefix?: string;
    dismissals: HomeBannerDismissals;
    onclosed: VoidAction;
  } = $props();
  const feed = homeFeed(untrack(() => account));
  let items = $state<UserSurvey[]>(cachedHomeItems(feed.surveys));
  function setItems(next: UserSurvey[]) {
    cacheHomeSurveys(feed, next);
    items = next;
  }
  let busy = $state<number | null>(null);
  let failed = $state<number | null>(null);
  let completed = $state<UserSurvey | null>(null);
  const visible = $derived(
    items.filter(
      (item) => item.appearance.tone === "danger" || dismissals.isVisible(`survey:${item.id}`)
    )
  );
  onMount(() => {
    const abort = new AbortController();
    async function refresh() {
      while (feed.surveyWrite && !abort.signal.aborted) await feed.surveyWrite;
      if (abort.signal.aborted) return;
      const version = feed.surveyVersion;
      try {
        const reply = unwrap(await api("/surveys", { signal: abort.signal }));
        if (!abort.signal.aborted && feed.surveyVersion === version) {
          setItems(reply.surveys ?? []);
        }
      } catch {
        if (!abort.signal.aborted && feed.surveyVersion === version) {
          items = cachedHomeItems(feed.surveys);
        }
      }
    }
    void refresh();
    return () => abort.abort();
  });
  function openSurvey(id: number) {
    window.history.pushState(null, "", surveyLink(routePrefix, id));
    window.dispatchEvent(new PopStateEvent("popstate"));
  }
  async function answer(item: UserSurvey, choice: number) {
    if (busy !== null) return;
    busy = item.id;
    failed = null;
    try {
      const updated = await updateHomeSurvey(feed, () => answerSurvey(api, item, choice));
      let next = items.map((row) => (row.id === item.id ? updated : row));
      if (updated.hide_answered_banner && updated.choice != null)
        next = next.filter((row) => row.id !== item.id);
      setItems(next);
      if (updated.choice != null) completed = updated;
      await refreshSurveyBalance(api, updated);
    } catch (error) {
      if (isSurveyClosed(error)) {
        setItems(items.filter((row) => row.id !== item.id));
        onclosed();
      } else failed = item.id;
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

{#each visible as item (item.id)}
  {const long = $derived(item.questions.length > 1)}
  <div class="survey-card" data-survey-id={item.id}>
    {#snippet dismissAction()}
      <HomeBannerClose
        {dismissals}
        bannerKey={`survey:${item.id}`}
        {t}
        label={t("wa_survey_dismiss")}
        disabled={busy !== null}
      />
    {/snippet}
    <HomeAnnouncement
      alignWithSubscription
      title={item.question}
      {...item.appearance}
      action={item.appearance.tone !== "danger" ? dismissAction : undefined}
    >
      {#if item.choice == null}<SurveyRewardBadge
          reward={surveyReward(item, t, language)}
          variant="success"
        />{/if}
      {#snippet below()}
        {#if item.choice == null && long}
          <div class="long-action">
            <span
              >{item.progress?.length
                ? t("wa_survey_answers_count", {
                    answered: item.progress.length,
                    total: item.questions.length,
                  })
                : t(
                    `wa_survey_questions_total_${unitPluralBucket(item.questions.length, language)}`,
                    { count: item.questions.length }
                  )}</span
            >
            <Button type="button" variant="secondary" onclick={() => openSurvey(item.id)}>
              {item.progress?.length ? t("wa_survey_continue") : t("wa_survey_start")}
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
          </div>
        {:else}
          {const reward = $derived(completedSurveyReward(item, t, language))}
          <div class="survey-result" role="status" tabindex="-1">
            <p>{t("wa_survey_completed")}</p>
            {#if reward}<SurveyRewardBadge
                reward={reward.text}
                variant={reward.variant}
                inline
              />{/if}
          </div>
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
  .survey-answers {
    display: grid;
    gap: var(--role-space-2, 8px);
  }
  .long-action {
    display: flex;
    gap: var(--role-space-2, 8px);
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
  p[role="alert"] {
    margin: 0.5rem 0 0;
  }
  .survey-result {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: var(--role-space-1, 4px) var(--role-space-2, 8px);
  }
  .survey-result p {
    margin: 0;
  }
</style>
