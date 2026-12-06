<script lang="ts">
  import { tick } from "svelte";
  import { AdminButton } from "$components/patterns/admin/index.js";
  import type { TranslateFn } from "$components/patterns/admin/types";
  import Button from "$components/ui/button.svelte";
  import Dialog from "$components/ui/dialog.svelte";
  import HomeAnnouncement from "../../webapp/HomeAnnouncement.svelte";
  import SurveyRewardBadge from "../../webapp/SurveyRewardBadge.svelte";
  import type { BannerAppearance } from "$lib/webapp/bannerAppearance";

  type Props = {
    at: TranslateFn;
    title: string;
    questions: { question: string; options: string[] }[];
    appearance: BannerAppearance;
    reward: string;
    onclose: () => void;
  };
  let { at, title, questions, appearance, reward, onclose }: Props = $props();
  let step = $state(-1);
  let content = $state<HTMLDivElement>();
  const question = $derived(questions[Math.max(0, step)]);
  const intro = $derived(questions.length > 1 && step === -1);
  const done = $derived(step >= questions.length);
  async function goTo(next: number) {
    step = next;
    await tick();
    content?.querySelector("button")?.focus();
  }
</script>

<Dialog
  open
  portal
  class="admin-dialog"
  title={at("survey_preview")}
  closeLabel={at("close")}
  {onclose}
  description={at("survey_preview_hint")}
>
  <div class="survey-preview" bind:this={content}>
    <HomeAnnouncement
      {...appearance}
      title={done
        ? at("survey_preview_done")
        : intro
          ? title
          : question?.question || at("survey_question")}
    >
      {#if intro}<SurveyRewardBadge {reward} />{/if}
      {#snippet below()}
        {#if done}
          <AdminButton type="button" size="sm" onclick={() => goTo(-1)}
            >{at("survey_preview_restart")}</AdminButton
          >
        {:else if intro}
          <AdminButton type="button" size="sm" onclick={() => goTo(0)}
            >{at("survey_start_button")}</AdminButton
          >
        {:else if question}
          <div class="choices">
            {#if questions.length > 1}<small
                >{at("survey_preview_step", { step: step + 1, total: questions.length })}</small
              >{/if}
            {#each question.options as option, i (i)}
              <Button variant="outline" type="button" onclick={() => goTo(Math.max(0, step) + 1)}
                >{option || at("survey_option", { n: i + 1 })}</Button
              >
            {/each}
            <SurveyRewardBadge {reward} fullWidth />
          </div>
        {/if}
      {/snippet}
    </HomeAnnouncement>
  </div>
</Dialog>

<style>
  .survey-preview {
    min-width: 0;
    padding-block: 0.4rem;
  }
  .choices {
    display: grid;
    gap: 8px;
  }
  .choices :global(button) {
    min-width: 0;
    justify-content: flex-start;
    text-align: start;
    white-space: normal;
    overflow-wrap: anywhere;
  }
</style>
