<script lang="ts">
  import { tick } from "svelte";
  import Badge from "$components/ui/badge.svelte";
  import Button from "$components/ui/button.svelte";
  import Card from "$components/ui/card.svelte";
  import Dialog from "$components/ui/dialog.svelte";
  import CopyLinkField from "$components/patterns/CopyLinkField.svelte";
  import { CheckCircle2 } from "$components/ui/icons.js";
  import { copyTextToClipboard } from "$lib/webapp/clipboard";
  import { getActionsStore } from "$lib/webapp/context";
  import { creditedSurveyRewards, type UserSurvey } from "$lib/webapp/userSurvey";
  import type { Translate, VoidAction } from "$lib/webapp/types";

  type Props = { survey: UserSurvey; t: Translate; onclose: VoidAction };
  let { survey, t, onclose }: Props = $props();
  const actions = getActionsStore();
  const rewards = $derived(creditedSurveyRewards(survey, t));
  let copied = $state(false);
  const answer = $derived(
    survey.questions.length === 1 && survey.choice != null ? survey.options[survey.choice] : ""
  );
  const description = $derived(
    !survey.promo_code && rewards.length === 0 && answer
      ? t("wa_survey_answered", { answer })
      : undefined
  );

  async function copyPromo(code: string) {
    copied = await copyTextToClipboard(code);
  }

  async function activatePromo(code: string) {
    onclose();
    await tick();
    await actions.handlePromoDeeplink(code);
  }
</script>

<Dialog
  open
  portal
  title={t("wa_survey_completed")}
  {description}
  closeLabel={t("wa_close")}
  {onclose}
>
  {#snippet titleIcon()}
    <CheckCircle2 size={23} />
  {/snippet}
  <div class="completion-body">
    {#if survey.promo_code}
      {@const code = survey.promo_code}
      <div>
        <h3>{t("wa_survey_promo_issued")}</h3>
        <CopyLinkField
          value={code}
          inputLabel={t("wa_promo_tariff_code_label")}
          copyLabel={t(copied ? "wa_copied" : "wa_copy")}
          {copied}
          oncopy={copyPromo}
        />
      </div>
      <Button class="wide" onclick={() => activatePromo(code)}>
        {t("wa_activate_promo_title")}
      </Button>
    {:else if rewards.length}
      <Card compact class="survey-completion-reward">
        <h3>{t("wa_survey_bonus_credited")}</h3>
        <ul role="list">
          {#each rewards as reward (reward.id)}<li><Badge wrap>{reward.text}</Badge></li>{/each}
        </ul>
      </Card>
    {/if}
    {#if !survey.promo_code}
      <Button class="wide" onclick={onclose}>{t("wa_ok")}</Button>
    {/if}
  </div>
</Dialog>

<style>
  .completion-body {
    display: grid;
    gap: 12px;
  }
  h3 {
    margin: 0 0 8px;
    font-size: 0.875rem;
  }
  ul {
    display: grid;
    gap: 6px;
    margin: 0;
    padding: 0;
    list-style: none;
    overflow-wrap: anywhere;
  }
  li :global([data-slot="badge"]) {
    line-height: 1.4;
  }
</style>
