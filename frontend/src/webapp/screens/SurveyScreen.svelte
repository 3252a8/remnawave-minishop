<script lang="ts">
  import { onMount, tick } from "svelte";
  import RadioGroup from "$components/ui/radio-group.svelte";
  import RadioGroupItem from "$components/ui/radio-group-item.svelte";
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import CopyLinkField from "$components/patterns/CopyLinkField.svelte";
  import ScreenHeading from "$components/patterns/webapp/ScreenHeading.svelte";
  import SurveyCompletionDialog from "../SurveyCompletionDialog.svelte";
  import SurveyRewardBadge from "../SurveyRewardBadge.svelte";
  import { CheckCircle2, FileText } from "$components/ui/icons.js";
  import { copyTextToClipboard } from "$lib/webapp/clipboard";
  import { getActionsStore } from "$lib/webapp/context";
  import { unwrap, type ApiClient } from "$lib/webapp/publicApi";
  import {
    answerSurvey,
    completedSurveyReward,
    isSurveyClosed,
    surveyReward,
    type UserSurvey,
  } from "$lib/webapp/userSurvey";
  import { homeFeed, updateHomeSurvey } from "$lib/webapp/homeFeedCache";
  import { refreshSurveyBalance } from "$lib/webapp/surveyBalance";
  import type { Translate, VoidAction } from "$lib/webapp/types";
  let {
    api,
    account,
    t,
    language,
    goHome,
    onclosed,
  }: {
    api: ApiClient["api"];
    account: string;
    t: Translate;
    language: string;
    goHome: VoidAction;
    onclosed: VoidAction;
  } = $props();
  const actions = getActionsStore();
  let survey = $state<UserSurvey | null>(null);
  let loading = $state(true),
    busy = $state(false),
    failed = $state(false),
    copied = $state(false);
  let choice = $state("");
  let completionOpen = $state(false);
  let questionTitle: HTMLElement | undefined = $state();
  const step = $derived(survey?.progress?.length ?? 0);
  const question = $derived(survey?.questions[step]);
  const reward = $derived(
    survey && !survey.closed && survey.choice == null ? surveyReward(survey, t, language) : ""
  );
  const received = $derived(
    survey && survey.choice != null ? completedSurveyReward(survey, t, language) : null
  );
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
    const currentSurvey = survey;
    if (!currentSurvey || !choice || busy) return;
    busy = true;
    failed = false;
    try {
      const updated = await updateHomeSurvey(homeFeed(account), () =>
        answerSurvey(api, currentSurvey, Number(choice))
      );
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
  <Card class="survey-heading-card">
    <ScreenHeading
      title={survey?.question || t("wa_survey_title")}
      back={{ label: t("wa_survey_home"), onclick: goHome }}
    >
      {#snippet icon()}<FileText />{/snippet}
      {#snippet meta()}
        {#if reward}<SurveyRewardBadge {reward} variant="success" inline />{/if}
      {/snippet}
    </ScreenHeading>
  </Card>
  {#if loading}
    <Card class="survey-body"><p class="survey-muted" role="status">{t("wa_loading")}</p></Card>
  {:else if !survey}
    <Card class="survey-body">
      <h2>{t("wa_survey_unavailable_title")}</h2>
      <p class="survey-muted">{t("wa_survey_unavailable_hint")}</p>
      <div class="survey-actions">
        <Button variant="secondary" onclick={() => load()}>{t("wa_retry")}</Button>
        <Button onclick={goHome}>{t("wa_survey_home")}</Button>
      </div>
    </Card>
  {:else}
    <Card class="survey-body">
      {#if survey.choice != null}
        <div class="completed">
          <CheckCircle2 size={28} />
          <h2 tabindex="-1" bind:this={questionTitle}>{t("wa_survey_completed")}</h2>
        </div>
        {#if received}<SurveyRewardBadge
            reward={received.text}
            variant={received.variant}
            inline
          />{/if}
        {#if survey.promo_code}
          <CopyLinkField
            value={survey.promo_code}
            inputLabel={t("wa_promo_tariff_code_label")}
            copyLabel={t(copied ? "wa_copied" : "wa_copy")}
            {copied}
            oncopy={async (code) => (copied = await copyTextToClipboard(code))}
          />
          <div class="survey-actions">
            <Button variant="secondary" onclick={goHome}>{t("wa_survey_home")}</Button>
            <Button
              onclick={() => survey?.promo_code && actions.handlePromoDeeplink(survey.promo_code)}
              >{t("wa_activate_promo_title")}</Button
            >
          </div>
        {:else}
          <Button class="wide" onclick={goHome}>{t("wa_survey_home")}</Button>
        {/if}
      {:else if question}
        <p class="survey-muted">
          {t("wa_survey_step", { step: step + 1, total: survey.questions.length })}
        </p>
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
    gap: var(--role-space-3, 12px);
  }
  form,
  fieldset,
  :global(.survey-body) {
    display: grid;
    gap: var(--role-space-3, 12px);
  }
  h2,
  p {
    margin: 0;
    overflow-wrap: anywhere;
  }
  h2 {
    font-size: 1.0625rem;
    line-height: 1.35;
  }
  /* Focus moves to these headings after an answer; a ring there reads as a box. */
  h2[tabindex="-1"]:focus {
    outline: none;
  }
  .survey-muted {
    color: var(--muted);
    font-size: 0.875rem;
  }
  .survey-actions {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(160px, 100%), 1fr));
    gap: var(--role-space-2, 8px);
  }
  fieldset {
    border: 0;
    padding: 0;
    margin: 0;
    min-width: 0;
    gap: var(--role-space-2, 8px);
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
    border-radius: var(--role-radius-tile, var(--radius));
    padding: 0.65rem 0.85rem;
    cursor: pointer;
  }
  .answer:has(:global([data-state="checked"])) {
    border-color: var(--accent);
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
    gap: 10px;
  }
  .completed :global(svg) {
    flex: none;
    color: var(--success);
  }
</style>
