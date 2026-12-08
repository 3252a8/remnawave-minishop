<script lang="ts">
  import { onMount, tick } from "svelte";
  import RadioGroup from "$components/ui/radio-group.svelte";
  import RadioGroupItem from "$components/ui/radio-group-item.svelte";
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import ScreenBackLink from "$components/patterns/webapp/ScreenBackLink.svelte";
  import SurveyCompletionDialog from "../SurveyCompletionDialog.svelte";
  import SurveyRewardBadge from "../SurveyRewardBadge.svelte";
  import { CheckCircle2 } from "$components/ui/icons.js";
  import { unwrap, type ApiClient } from "$lib/webapp/publicApi";
  import {
    answerSurvey,
    completedSurveyReward,
    isSurveyClosed,
    surveyReward,
    type UserSurvey,
  } from "$lib/webapp/userSurvey";
  import { refreshSurveyBalance } from "$lib/webapp/surveyBalance";
  import type { Translate, VoidAction } from "$lib/webapp/types";
  let {
    api,
    t,
    language,
    goHome,
    onclosed,
  }: {
    api: ApiClient["api"];
    t: Translate;
    language: string;
    goHome: VoidAction;
    onclosed: VoidAction;
  } = $props();
  let survey = $state<UserSurvey | null>(null);
  let loading = $state(true),
    busy = $state(false),
    failed = $state(false);
  let choice = $state("");
  let completionOpen = $state(false);
  let questionTitle: HTMLElement | undefined = $state();
  const step = $derived(survey?.progress?.length ?? 0);
  const question = $derived(survey?.questions[step]);
  async function load(signal?: AbortSignal) {
    loading = true;
    failed = false;
    try {
      const id = Number(new URLSearchParams(window.location.search).get("survey"));
      const reply = unwrap(await api(`/surveys?id=${id}`, { signal }));
      if (!signal?.aborted) survey = reply.surveys.find((s) => s.id === id) ?? null;
    } catch (error) {
      if (!signal?.aborted) {
        survey = null;
        if (isSurveyClosed(error)) onclosed();
      }
    } finally {
      if (!signal?.aborted) loading = false;
    }
  }
  onMount(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  });
  async function submit() {
    if (!survey || !choice || busy) return;
    busy = true;
    failed = false;
    try {
      const updated = await answerSurvey(api, survey, Number(choice));
      survey = updated;
      choice = "";
      if (updated.choice != null) completionOpen = true;
      else {
        await tick();
        questionTitle?.focus();
      }
      await refreshSurveyBalance(api, updated);
    } catch (error) {
      if (isSurveyClosed(error)) {
        survey = null;
        onclosed();
      } else failed = true;
    } finally {
      busy = false;
    }
  }
  async function closeCompletion() {
    completionOpen = false;
    await tick();
    questionTitle?.focus({ preventScroll: true });
  }
</script>

<main class="content with-nav survey-page">
  <ScreenBackLink label={t("wa_survey_home")} onclick={goHome} />
  {#if loading}
    <p role="status">{t("wa_loading")}</p>
  {:else if !survey}
    <Card class="survey-body"
      ><h1>{t("wa_survey_unavailable")}</h1><Button variant="secondary" onclick={() => load()}
        >{t("wa_retry")}</Button
      ></Card
    >
  {:else}
    <header>
      <h1>{survey.question}</h1>
      {#if !survey.closed && survey.choice == null}
        <SurveyRewardBadge reward={surveyReward(survey, t, language)} />
      {/if}
    </header>
    <Card class="survey-body">
      {#if survey.choice != null}
        {@const reward = completedSurveyReward(survey, t, language)}
        <div class="completed"
          ><CheckCircle2 size={32} /><h2 tabindex="-1" bind:this={questionTitle}
            >{t("wa_survey_completed")}</h2
          ></div
        >
        {#if reward}<SurveyRewardBadge reward={reward.text} variant={reward.variant} />{/if}
        {#if survey.promo_code}<p class="promo"
            >{t("wa_survey_promo", { code: survey.promo_code })}</p
          >{/if}
        <Button onclick={goHome}>{t("wa_survey_home")}</Button>
      {:else if question}
        <p class="step">{t("wa_survey_step", { step: step + 1, total: survey.questions.length })}</p
        >
        <progress
          aria-label={t("wa_survey_answers_count", {
            answered: step,
            total: survey.questions.length,
          })}
          value={step}
          max={survey.questions.length}
        ></progress>
        <form
          onsubmit={(event) => {
            event.preventDefault();
            void submit();
          }}
        >
          <fieldset disabled={busy} aria-labelledby="survey-question">
            <h2 id="survey-question" tabindex="-1" bind:this={questionTitle}>{question.question}</h2
            >
            <RadioGroup
              name="survey-choice"
              bind:value={choice}
              disabled={busy}
              aria-labelledby="survey-question"
            >
              {#each question.options as option, index (option)}
                <label class="answer" for={`survey-choice-${index}`}>
                  <RadioGroupItem
                    id={`survey-choice-${index}`}
                    value={String(index)}
                    ariaLabel={option}
                  />
                  <span>{option}</span>
                </label>
              {/each}
            </RadioGroup>
          </fieldset>
          {#if failed}<p role="alert">{t("wa_survey_unavailable")}</p>{/if}
          <Button type="submit" disabled={!choice || busy}
            >{t(
              step + 1 === survey.questions.length ? "wa_survey_finish" : "wa_survey_next"
            )}</Button
          >
        </form>
      {/if}
    </Card>
  {/if}
</main>

{#if completionOpen && survey}
  <SurveyCompletionDialog {survey} {t} {language} onclose={closeCompletion} />
{/if}

<style>
  .survey-page {
    width: min(100%, 44rem);
    margin-inline: auto;
    display: grid;
    align-content: start;
    gap: 1rem;
  }
  header,
  form,
  fieldset,
  :global(.survey-body) {
    display: grid;
    gap: 0.8rem;
  }
  header {
    gap: 0.25rem;
  }
  h1,
  h2,
  p {
    margin: 0;
    overflow-wrap: anywhere;
  }
  h1 {
    font-size: clamp(1.4rem, 4vw, 2rem);
  }
  h2 {
    font-size: 1.18rem;
  }
  .step {
    color: var(--muted);
    font-size: 0.9rem;
  }
  fieldset {
    border: 0;
    padding: 0;
    margin: 0;
    min-width: 0;
    gap: 0.55rem;
  }
  fieldset h2 {
    margin-block: 0.25rem;
  }
  .answer {
    display: flex;
    align-items: center;
    gap: 0.75rem;
    min-height: 44px;
    border: 1px solid var(--border);
    border-radius: var(--radius);
    padding: 0.65rem 0.85rem;
    cursor: pointer;
  }
  .answer:has(:global([data-state="checked"])) {
    border-color: var(--accent);
    background: color-mix(in srgb, var(--accent) 9%, var(--panel));
  }
  .answer span {
    min-width: 0;
    overflow-wrap: anywhere;
  }
  progress {
    width: 100%;
    height: 0.4rem;
    border: none;
    border-radius: 1rem;
    overflow: hidden;
  }
  progress::-webkit-progress-bar {
    background: var(--border);
  }
  progress::-webkit-progress-value {
    background: var(--accent);
  }
  .completed {
    display: flex;
    align-items: center;
    gap: 0.75rem;
  }
  .completed :global(svg) {
    color: var(--success);
  }
  .promo {
    font-weight: 600;
    overflow-wrap: anywhere;
  }
</style>
