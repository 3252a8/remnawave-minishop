<script lang="ts">
  import ReferralRewardDialog from "$components/patterns/ReferralRewardDialog.svelte";
  import type { Translate } from "$lib/webapp/types.js";

  // The window where the customer chooses days or money for the friends' purchases.
  let {
    choice,
    onconfirm,
    onclose,
    t,
  }: {
    choice: string;
    onconfirm: (choice: "days" | "balance") => Promise<boolean>;
    onclose: () => void;
    t: Translate;
  } = $props();
</script>

<ReferralRewardDialog
  current={choice === "balance" ? "balance" : "days"}
  labels={{
    title: t("wa_referral_choice_title"),
    description: t("wa_referral_choice_hint"),
    days: t("wa_referral_choice_days"),
    balance: t("wa_referral_choice_balance"),
    confirm: t("wa_referral_choice_confirm"),
    cancel: t("wa_cancel"),
    error: t("wa_referral_choice_failed"),
  }}
  {onconfirm}
  {onclose}
/>
