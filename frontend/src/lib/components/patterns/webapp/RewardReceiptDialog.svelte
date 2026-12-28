<script lang="ts">
  import { tick } from "svelte";
  import Badge from "$components/ui/badge.svelte";
  import Button from "$components/ui/button.svelte";
  import Dialog from "$components/ui/dialog.svelte";
  import CopyLinkField from "$components/patterns/CopyLinkField.svelte";
  import {
    CalendarDays,
    CheckCircle2,
    CircleX,
    Clock,
    Gift,
    Ticket,
    WalletCards,
  } from "$components/ui/icons.js";
  import { copyTextToClipboard } from "$lib/webapp/clipboard";
  import type { RewardLine } from "$lib/webapp/rewardPresentation";
  import type { Translate, VoidAction } from "$lib/webapp/types";

  type Status = "applied" | "pending" | "awaiting_payment" | "failed" | "code" | "complete";
  type Props = {
    title: string;
    description?: string;
    status: Status;
    rewards?: RewardLine[];
    promo?: { code: string; activate: (code: string) => Promise<unknown> };
    t: Translate;
    onclose: VoidAction;
  };
  let { title, description, status, rewards = [], promo, t, onclose }: Props = $props();
  let copied = $state(false);
  const headings = {
    applied: "wa_survey_bonus_credited",
    pending: "wa_reward_pending",
    awaiting_payment: "wa_reward_awaiting_payment",
    failed: "wa_reward_delivery_failed",
    code: "wa_survey_promo_issued",
  } as const;
  const icons = { days: CalendarDays, regular: Gift, premium: Gift, balance: WalletCards };
  const promoTerms = $derived(rewards.map((reward) => reward.text).join(" · "));

  async function activatePromo(code: string) {
    const activate = promo?.activate;
    onclose();
    await tick();
    await activate?.(code);
  }
</script>

<Dialog open portal {title} {description} closeLabel={t("wa_close")} {onclose}>
  {#snippet titleIcon()}
    {#if status === "awaiting_payment" || status === "pending"}
      <Clock size={23} />
    {:else if status === "code"}
      <Ticket size={23} />
    {:else if status === "failed"}
      <CircleX size={23} />
    {:else}
      <CheckCircle2 size={23} />
    {/if}
  {/snippet}
  <div class="receipt">
    {#if status !== "complete"}
      <section class="receipt-details">
        {#if promo && promoTerms}
          <h3
            ><Badge variant="success" wrap
              >{t("wa_survey_promo_issued_with_terms", { terms: promoTerms })}</Badge
            ></h3
          >
        {:else}
          <h3>{t(headings[status])}</h3>
        {/if}
        {#if status === "awaiting_payment"}
          <p>{t("wa_reward_awaiting_payment_hint")}</p>
        {:else if status === "pending"}
          <p>{t("wa_reward_pending_hint")}</p>
        {:else if status === "failed"}
          <p>{t("wa_reward_delivery_failed_hint")}</p>
        {/if}
        {#if rewards.length && !promo}
          <ul role="list">
            {#each rewards as reward (reward.id)}
              {const Icon = $derived(icons[reward.id])}
              <li><Icon size={16} aria-hidden="true" /><span>{reward.text}</span></li>
            {/each}
          </ul>
        {/if}
        {#if promo}
          <CopyLinkField
            value={promo.code}
            inputLabel={t("wa_promo_tariff_code_label")}
            copyLabel={t(copied ? "wa_copied" : "wa_copy")}
            {copied}
            oncopy={async (code) => (copied = await copyTextToClipboard(code))}
          />
        {/if}
      </section>
    {/if}
    {#if promo}
      <Button class="wide" onclick={() => activatePromo(promo.code)}>
        {t("wa_activate_promo_title")}
      </Button>
    {:else}
      <Button class="wide" onclick={onclose}>{t("wa_ok")}</Button>
    {/if}
  </div>
</Dialog>

<style>
  .receipt,
  .receipt-details {
    display: grid;
    gap: var(--role-space-3, 12px);
    min-width: 0;
  }
  h3,
  p,
  ul {
    margin: 0;
  }
  h3 {
    font-size: 0.9375rem;
  }
  h3 :global([data-slot="badge"]) {
    line-height: 1.3;
  }
  p {
    color: var(--muted);
  }
  ul {
    display: grid;
    gap: 6px;
    padding: 0;
    list-style: none;
  }
  li {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    align-items: center;
    gap: 10px;
    border: 1px solid var(--border);
    border-radius: var(--role-radius-tile, var(--radius));
    padding: var(--role-space-2, 8px) var(--role-space-3, 12px);
    overflow-wrap: anywhere;
  }
</style>
