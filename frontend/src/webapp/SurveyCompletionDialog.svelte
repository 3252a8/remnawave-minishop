<script lang="ts">
  import RewardReceiptDialog from "$components/patterns/webapp/RewardReceiptDialog.svelte";
  import { getActionsStore } from "$lib/webapp/context";
  import { rewardTerms } from "$lib/webapp/rewardPresentation";
  import type { UserSurvey } from "$lib/webapp/userSurvey";
  import type { Translate, VoidAction } from "$lib/webapp/types";

  type Props = { survey: UserSurvey; t: Translate; language: string; onclose: VoidAction };
  let { survey, t, language, onclose }: Props = $props();
  const actions = getActionsStore();
  const rewards = $derived(
    survey.mode === "none"
      ? []
      : rewardTerms(survey, t, { language: survey.promo_code ? language : undefined })
  );
  const answer = $derived(
    survey.questions.length === 1 && survey.choice != null ? survey.options[survey.choice] : ""
  );
  const status = $derived(
    survey.promo_code ? "code" : rewards.length ? (survey.reward_status ?? "applied") : "complete"
  );
</script>

<RewardReceiptDialog
  title={t("wa_survey_completed")}
  description={answer ? t("wa_survey_answered", { answer }) : undefined}
  {status}
  {rewards}
  promo={survey.promo_code
    ? { code: survey.promo_code, activate: (code) => actions.handlePromoDeeplink(code) }
    : undefined}
  {t}
  {onclose}
/>
