<script lang="ts">
  import AvatarImage from "$components/patterns/webapp/AvatarImage.svelte";
  import Card from "$components/ui/card.svelte";
  import { UserRound, WalletCards } from "$components/ui/icons.js";
  import { formatMoney } from "$lib/webapp/formatters.js";
  import type { BalanceView, Translate, VoidAction } from "$lib/webapp/types.js";
  import { fitWords } from "../home/fitWords.js";
  import type { PlanFact } from "./settingsState";

  // The profile as a view of a theme: «A line» — who it is and the balance in one low row —
  // or «A pass», a badge with a slot for its ribbon, the plan and its end on the strip below.
  let {
    variant,
    name,
    email,
    telegram,
    avatar,
    avatarFallback,
    balance,
    plan,
    tariffName,
    ontopup,
    t,
  }: {
    variant: "line" | "pass";
    name: string;
    /** The address, or "" when none is linked or the shop has no sign-in by email. */
    email: string;
    /** «TG ID 123», or the word that Telegram is not linked. */
    telegram: string;
    avatar: string;
    avatarFallback: string;
    /** Null where the customer has no balance to see. */
    balance: BalanceView | null;
    plan: PlanFact;
    tariffName: string;
    ontopup: VoidAction;
    t: Translate;
  } = $props();

  const shown = $derived(name || email || telegram);
  const lines = $derived([email, telegram].filter((line) => line && line !== shown));
</script>

{#snippet face(size: number)}
  <div class="settings-avatar">
    <AvatarImage src={avatar} fallbackSrc={avatarFallback} alt={t("wa_settings_avatar_alt")}>
      {#snippet placeholder()}<UserRound {size} />{/snippet}
    </AvatarImage>
  </div>
{/snippet}
{#snippet money()}
  {#if balance?.enabled}
    <button
      class="settings-profile-balance settings-balance"
      type="button"
      onclick={ontopup}
      aria-label={`${t("wa_balance_title", {}, "Balance")}: ${formatMoney(balance.amount, balance.currency)}. ${t("wa_balance_topup_short", {}, "Top up")}`}
    >
      <WalletCards size={17} />
      <strong>{formatMoney(balance.amount, balance.currency)}</strong>
    </button>
  {:else if balance}
    <div class="settings-profile-balance settings-balance">
      <WalletCards size={17} />
      <span class="sr-only">{t("wa_balance_title", {}, "Balance")}:</span>
      <strong>{formatMoney(balance.amount, balance.currency)}</strong>
    </div>
  {/if}
{/snippet}

{#if variant === "line"}
  <Card data-part="settings.profile" class="settings-profile settings-line">
    {@render face(24)}
    <div class="settings-line-who">
      <strong>{shown}</strong>
      {#if lines[0]}<small>{lines[0]}</small>{/if}
    </div>
    {@render money()}
  </Card>
{:else}
  <Card data-part="settings.profile" class="settings-profile settings-pass">
    <i class="settings-pass-slot" aria-hidden="true"></i>
    <div class="settings-pass-body" {@attach fitWords}>
      {@render face(38)}
      <div class="settings-pass-who">
        <strong class="settings-pass-name">{shown}</strong>
        {#each lines as line (line)}<small>{line}</small>{/each}
      </div>
      {@render money()}
    </div>
    <div class="settings-pass-strip" data-plan={plan.state}>
      {#if plan.state === "none"}<strong>{t("wa_settings_plan_none")}</strong>
      {:else}
        <strong>{tariffName || t("wa_home_subscription_active")}</strong>
        {#if plan.state === "until"}
          <span>{t("wa_settings_profile_until", { date: plan.date })}</span>
        {:else if plan.state === "forever"}<span>{t("wa_settings_plan_forever")}</span>{/if}
      {/if}
    </div>
  </Card>
{/if}
