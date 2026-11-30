<script lang="ts">
  import { AdminButton } from "$components/patterns/admin/index.js";
  import type { TranslateFn } from "$components/patterns/admin/types";
  import Dialog from "$components/ui/dialog.svelte";
  import HomeAnnouncement from "../../webapp/HomeAnnouncement.svelte";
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
  const question = $derived(questions[Math.max(0, step)]);
  const intro = $derived(questions.length > 1 && step === -1);
  const done = $derived(step >= questions.length);
  function next() {
    step = Math.max(0, step) + 1;
  }
</script>

<Dialog
  open
  portal
  title={at("survey_preview")}
  closeLabel={at("close")}
  {onclose}
  description={at("survey_preview_hint")}
>
  <div class="survey-preview">
    <HomeAnnouncement
      {...appearance}
      title={done
        ? at("survey_preview_done")
        : intro
          ? title
          : question?.question || at("survey_question")}
      period={done ? "" : reward}
    >
      {#if done}<AdminButton type="button" size="sm" onclick={() => (step = -1)}
          >{at("survey_preview_restart")}</AdminButton
        >
      {:else if intro}<AdminButton type="button" size="sm" onclick={() => (step = 0)}
          >{at("survey_start_button")}</AdminButton
        >
      {:else if question}
        {#if questions.length > 1}<small
            >{at("survey_preview_step", { step: step + 1, total: questions.length })}</small
          >{/if}
        <div class="choices"
          >{#each question.options as option, i (i)}
            <AdminButton type="button" size="sm" onclick={next}
              >{option || at("survey_option", { n: i + 1 })}</AdminButton
            >
          {/each}</div
        >
      {/if}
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
    gap: 0.45rem;
    margin-top: 0.45rem;
  }
  .choices :global(button) {
    white-space: normal;
    overflow-wrap: anywhere;
  }
</style>
