<script lang="ts">
  import {
    AdminBadge,
    AdminButton,
    AdminField,
    AdminSelect,
  } from "$components/patterns/admin/index.js";
  import { CircleQuestionMark, Gift } from "$components/ui/icons.js";
  import { Input } from "$components/ui/index.js";
  import { Popover } from "$components/ui/primitives.js";
  import Dialog from "$components/ui/dialog.svelte";
  import { fmtAmount, fmtQuantity, moneySymbol } from "$lib/admin/format";
  import { currencyScale, majorInputToMinor, minorToMajorInput } from "$lib/admin/money";
  import { rewardRoles } from "$lib/admin/referralTrafficDraft";
  import { adminDurationLabel } from "$lib/admin/tariffPeriods";
  import type { DraftRow, TranslateFn } from "./tariffEditorTabUtils";

  type Props = {
    row: DraftRow;
    at: TranslateFn;
    balanceCurrency: string;
    balanceEnabled: boolean;
    onapply: (fields: DraftRow) => void;
  };
  let { row, at, balanceCurrency, balanceEnabled, onapply }: Props = $props();
  let draft = $state<DraftRow | null>(null);
  const formId = $props.id();
  const period = $derived(adminDurationLabel(row.duration_days, at) || at("tariff_period_days"));
  const traffic = $derived([
    {
      field: "regular_gb",
      label: at("period_rewards_regular"),
      badge: at("period_rewards_regular_badge"),
    },
    {
      field: "premium_gb",
      label: at("period_rewards_premium"),
      badge: at("period_rewards_premium_badge"),
    },
  ]);
  const modes = $derived([
    { value: "carry", label: at("period_rewards_carry") },
    { value: "permanent", label: at("period_rewards_permanent") },
  ]);
  const locale = $derived(at("period_plural_locale"));
  const compact = $derived(
    new Intl.NumberFormat(locale, { notation: "compact", maximumFractionDigits: 2 })
  );
  // Admins type balance rewards in major units like tariff prices; the row keeps minor units.
  const balanceScale = $derived(currencyScale(balanceCurrency));
  const balanceSymbol = $derived(moneySymbol(balanceCurrency));
  const balanceKeys = rewardRoles.map((role) => `${role}_balance_minor`);
  const recipients = $derived(at("period_rewards_pair_order"));
  const resources = $derived([
    {
      label: at("period_rewards_days"),
      keys: ["referral_inviter", "referral_referee"],
      unit: at("period_rewards_days_unit"),
      scale: 0,
      format: fmtQuantity,
    },
    {
      label: at("period_rewards_balance"),
      keys: balanceKeys,
      unit: balanceSymbol,
      scale: balanceScale,
      format: fmtAmount,
    },
    ...traffic.map(({ field, badge }) => ({
      label: badge,
      keys: rewardRoles.map((role) => `${role}_${field}`),
      unit: at("period_rewards_gb_unit"),
      scale: 0,
      format: fmtQuantity,
    })),
  ]);
  const nbsp = String.fromCharCode(160);
  const configured = $derived(
    resources
      .filter((resource) => resource.keys.some((key) => Number(row[key]) > 0))
      .map((resource) => {
        const values = resource.keys.map((key) => Number(row[key] || 0) / 10 ** resource.scale);
        const pair = values
          .map((value) => (value >= 1000000 ? compact.format(value) : resource.format(value)))
          .join(" / ");
        const exact = values.map((value) => resource.format(value)).join(" / ");
        return {
          label: resource.label,
          pair: pair + nbsp + resource.unit,
          detail: resource.label + " · " + recipients + " · " + exact + nbsp + resource.unit,
        };
      })
  );
  const summary = $derived(configured.map((resource) => resource.detail).join(" · "));
  const title = $derived(at("period_rewards_for_period", { period }));
  const balanceLegend = $derived(at("period_rewards_balance_in", { currency: balanceSymbol }));
  const modeLegend = $derived(at("period_rewards_mode_heading"));

  function edit() {
    const fields = resources.flatMap((resource) => resource.keys);
    const next: DraftRow = Object.fromEntries(fields.map((key) => [key, row[key] ?? ""]));
    for (const key of balanceKeys) next[key] = minorToMajorInput(row[key], balanceScale);
    for (const role of rewardRoles)
      next[`${role}_traffic_mode`] = row[`${role}_traffic_mode`] || "carry";
    draft = next;
  }

  function apply(fields: DraftRow) {
    const minor = balanceKeys.map((key) => [key, majorInputToMinor(fields[key], balanceScale)]);
    onapply({ ...fields, ...Object.fromEntries(minor) });
  }
</script>

{#snippet help(topic: string, text: string)}
  <Popover.Root>
    <Popover.Trigger
      type="button"
      class="period-reward-help"
      aria-label={at("period_rewards_help", { topic })}
    >
      <CircleQuestionMark size={14} />
    </Popover.Trigger>
    <Popover.Portal>
      <Popover.Content
        class="period-reward-help-content"
        side="top"
        align="start"
        sideOffset={6}
        collisionPadding={12}
      >
        {text}
      </Popover.Content>
    </Popover.Portal>
  </Popover.Root>
{/snippet}

<div class="period-reward-strip">
  {#if configured.length}<small class="reward-order">{recipients}</small>{/if}
  <AdminButton
    size="icon"
    variant="icon"
    class="period-reward-action"
    aria-haspopup="dialog"
    aria-label={summary ? `${title} · ${summary}` : title}
    {title}
    onclick={edit}
  >
    <Gift size={16} />
  </AdminButton>
  {#if configured.length}
    <ul class="period-reward-tags" aria-label={at("period_rewards_action")}>
      {#each configured as resource (resource.label)}
        <li
          ><AdminBadge title={resource.detail}
            ><span class="reward-label">{resource.label}</span><strong>{resource.pair}</strong
            ></AdminBadge
          ></li
        >
      {/each}
    </ul>
  {:else}
    <span class="period-reward-empty">{at("period_rewards_empty")}</span>
  {/if}
</div>

<Dialog
  open={draft !== null}
  {title}
  description={at("period_rewards_dialog_hint")}
  closeLabel={at("close")}
  onclose={() => (draft = null)}
  portal
  class="admin-dialog period-reward-dialog"
>
  {#if draft}
    <form
      id={formId}
      class="reward-recipients"
      onsubmit={(event) => {
        event.preventDefault();
        if (draft) apply(draft);
        draft = null;
      }}
    >
      <fieldset class="reward-pair">
        <legend>{at("period_rewards_days")}</legend>
        <div class="reward-pair-fields">
          {#each rewardRoles as role (role)}
            <AdminField label={at(`reward_role_${role}`)}>
              <Input
                type="number"
                min="0"
                step="1"
                placeholder="0"
                aria-label={at(`reward_role_${role}`)}
                bind:value={draft[`referral_${role}`]}
              />
            </AdminField>
          {/each}
        </div>
      </fieldset>
      <fieldset class="reward-pair" aria-label={balanceLegend}>
        <legend
          >{balanceLegend}{@render help(balanceLegend, at("period_rewards_balance_hint"))}</legend
        >
        <div class="reward-pair-fields">
          {#each rewardRoles as role (role)}
            <AdminField label={at(`reward_role_${role}`)}>
              <Input
                type="number"
                min="0"
                max={10 ** (15 - balanceScale)}
                step={10 ** -balanceScale}
                placeholder="0"
                aria-label={at(`reward_role_${role}`)}
                bind:value={draft[`${role}_balance_minor`]}
              />
            </AdminField>
          {/each}
        </div>
        {#if !balanceEnabled}<small>{at("period_rewards_balance_disabled")}</small>{/if}
      </fieldset>
      {#each traffic as resource (resource.field)}
        <fieldset class="reward-pair">
          <legend>{resource.label}</legend>
          <div class="reward-pair-fields">
            {#each rewardRoles as role (role)}
              <AdminField label={at(`reward_role_${role}`)}>
                <Input
                  type="number"
                  min="0"
                  max="1000000"
                  step="0.001"
                  placeholder="0"
                  aria-label={at(`reward_role_${role}`)}
                  bind:value={draft[`${role}_${resource.field}`]}
                />
              </AdminField>
            {/each}
          </div>
        </fieldset>
      {/each}
      <fieldset class="reward-pair" aria-label={modeLegend}>
        <legend>{modeLegend}{@render help(modeLegend, at("period_rewards_traffic_hint"))}</legend>
        <div class="reward-pair-fields">
          {#each rewardRoles as role (role)}
            <AdminField label={at(`reward_role_${role}`)}>
              <AdminSelect
                value={String(draft[`${role}_traffic_mode`])}
                items={modes}
                ariaLabel={at(`reward_role_${role}`)}
                onValueChange={(value) => {
                  if (draft) draft[`${role}_traffic_mode`] = value;
                }}
              />
            </AdminField>
          {/each}
        </div>
      </fieldset>
    </form>
  {/if}
  {#snippet footer()}
    <div class="admin-dialog-actions">
      <AdminButton onclick={() => (draft = null)}>{at("btn_cancel")}</AdminButton>
      <AdminButton type="submit" form={formId} variant="primary"
        >{at("period_rewards_apply")}</AdminButton
      >
    </div>
  {/snippet}
</Dialog>

<style>
  .period-reward-strip {
    grid-column: 2 / -1;
    display: grid;
    grid-template-columns: 36px minmax(0, 1fr);
    align-items: start;
    gap: 6px 8px;
    min-width: 0;
    padding-block-end: 8px;
    border-bottom: 1px solid var(--admin-border);
  }
  .period-reward-strip :global(.period-reward-action) {
    align-self: start;
  }
  .reward-order {
    grid-column: 1 / -1;
    color: var(--admin-muted);
    font-size: 12px;
  }
  .period-reward-tags {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 5px;
    min-width: 0;
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .period-reward-tags li {
    display: flex;
  }
  .period-reward-tags :global(.admin-badge) {
    box-sizing: border-box;
    display: grid;
    align-content: center;
    justify-items: start;
    gap: 1px;
    height: 36px;
    padding: 2px 8px;
    line-height: 1.1;
    white-space: nowrap;
  }
  .reward-label {
    font-size: 10px;
    color: var(--admin-muted);
  }
  .period-reward-tags strong {
    font-size: 12px;
    font-variant-numeric: tabular-nums;
  }
  .period-reward-empty {
    align-self: center;
  }
  .period-reward-empty,
  .reward-pair small {
    font-size: 12px;
    color: var(--admin-muted);
  }
  .reward-recipients {
    display: grid;
    gap: 12px;
  }
  .reward-pair {
    min-width: 0;
    margin: 0;
    padding: 10px 0 0;
    border: 0;
    border-top: 1px solid var(--admin-border);
  }
  .reward-pair legend {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-weight: 600;
    padding: 0 8px 0 0;
  }
  .reward-pair :global(.period-reward-help) {
    display: inline-grid;
    place-items: center;
    width: 22px;
    height: 22px;
    padding: 0;
    border: 0;
    border-radius: 999px;
    background: transparent;
    color: var(--admin-muted);
    cursor: help;
  }
  .reward-pair :global(.period-reward-help:hover),
  .reward-pair :global(.period-reward-help[data-state="open"]) {
    color: var(--admin-text);
  }
  .reward-pair :global(.period-reward-help:focus-visible) {
    outline: none;
    box-shadow: 0 0 0 2px var(--admin-ring);
  }
  :global(.period-reward-help-content) {
    z-index: 260;
    box-sizing: border-box;
    width: min(300px, calc(100vw - 32px));
    padding: 10px 12px;
    border: 1px solid var(--admin-border);
    border-radius: 9px;
    background: var(--admin-surface);
    box-shadow: var(--shadow-popover);
    color: var(--admin-text);
    font-size: 13px;
    line-height: 1.45;
  }
  .reward-pair-fields {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
  }
  .reward-pair-fields > :global(*) {
    min-width: 0;
  }
  .reward-pair small {
    display: block;
    margin-top: 6px;
  }
  @media (max-width: 720px) {
    .period-reward-strip {
      grid-column: 1;
      padding: 0;
      border: 0;
    }
    .reward-pair-fields {
      column-gap: 8px;
    }
  }
</style>
