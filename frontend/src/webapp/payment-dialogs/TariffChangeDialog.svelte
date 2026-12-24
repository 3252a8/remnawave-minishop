<script lang="ts">
  import { ArrowRight, CheckCircle2 } from "$components/ui/icons.js";
  import Button from "$components/ui/button.svelte";
  import Dialog from "$components/ui/dialog.svelte";
  import {
    DialogOptionsSkeleton,
    EmptyCard,
    PaymentMethodPicker,
  } from "$components/patterns/webapp/index.js";
  import TariffLimitFacts from "$components/patterns/webapp/TariffLimitFacts.svelte";
  import type { RememberedDialogHeight } from "$lib/webapp/purchaseDialogLoading.svelte.js";
  import { actionKey, tariffLimitFacts } from "$lib/webapp/tariffs.js";
  import type {
    PaymentMethodView,
    TariffChangeAction,
    TariffChangeOptions,
    TariffChangeTarget,
    Translate,
    VoidAction,
  } from "$lib/webapp/types.js";

  // The tariff change without a checkout template; with one,
  // `checkout/TariffChangeWindow.svelte` draws the same choice from its blocks.
  let {
    open,
    description = "",
    options,
    selectedTarget = $bindable(null),
    selectedAction = $bindable(null),
    methods,
    selectedMethod = $bindable(""),
    methodSelected = false,
    methodsDisplayMode = "dropdown",
    busy = false,
    height,
    actionTitle,
    onContinue,
    onclose,
    t,
  }: {
    open: boolean;
    description?: string;
    options: TariffChangeOptions | null;
    selectedTarget?: TariffChangeTarget | null;
    selectedAction?: TariffChangeAction | null;
    methods: PaymentMethodView[];
    selectedMethod?: string;
    methodSelected?: boolean;
    methodsDisplayMode?: string;
    busy?: boolean;
    height: RememberedDialogHeight;
    actionTitle: (action: TariffChangeAction | null) => string;
    onContinue: VoidAction;
    onclose: VoidAction;
    t: Translate;
  } = $props();
</script>

<Dialog
  {open}
  title={t("wa_change_tariff")}
  {description}
  closeLabel={t("wa_close")}
  {onclose}
  class="payment-dialog-card webapp-tariff-change-dialog"
>
  <div
    class="payment-dialog-body"
    style={height.loadingStyle(!options)}
    {@attach height.track(() => !options)}
  >
    {#if !options}
      <DialogOptionsSkeleton
        label={t("wa_tariff_options_loading")}
        actions={2}
        rows={2}
        methods={0}
        showMeta={false}
      />
    {:else if options?.targets?.length}
      <p class="section-kicker">{t("wa_tariff_change_targets_title")}</p>
      <div class="tariff-action-list">
        {#each options.targets as target, index (index)}
          <button
            class={[
              "tariff-action-card",
              { active: selectedTarget?.tariff_key === target.tariff_key },
            ]}
            type="button"
            aria-pressed={selectedTarget?.tariff_key === target.tariff_key}
            onclick={() => {
              selectedTarget = target;
              selectedAction = target.actions?.[0] || null;
            }}
          >
            <div class="tariff-action-heading">
              <strong>{target.title}</strong>
              <TariffLimitFacts compact inline facts={tariffLimitFacts(target, { t })} {t} />
            </div>
            <div class="tariff-action-copy">
              {#if target.description?.trim()}
                <small>{target.description}</small>
              {/if}
              <span class="tariff-action-meta">
                <em
                  >{target.billing_model === "traffic"
                    ? t("wa_tariff_model_traffic")
                    : t("wa_tariff_model_period")}</em
                >
                {#if selectedTarget?.tariff_key === target.tariff_key}
                  <CheckCircle2 size={18} />
                {:else}
                  <ArrowRight size={17} />
                {/if}
              </span>
            </div>
          </button>
        {/each}
      </div>
      {#if selectedTarget?.actions?.length}
        <div class="payment-divider" aria-hidden="true"></div>
        <p class="section-kicker">{t("wa_tariff_change_strategy_title")}</p>
        <div class="option-list">
          {#each selectedTarget.actions as action, index (index)}
            <button
              class={[
                "option-row change-action-row",
                { active: actionKey(selectedAction) === actionKey(action) },
              ]}
              type="button"
              onclick={() => (selectedAction = action)}
            >
              <span class="option-row-main">
                <strong>{actionTitle(action)}</strong>
                {#if action.mode === "recalc_days"}
                  <small
                    >{t("wa_tariff_change_recalc_hint", {
                      days: Number(action.remaining_days || 0),
                    })}</small
                  >
                {:else if action.mode === "convert_days_to_gb"}
                  <small
                    >{t("wa_tariff_change_convert_hint", {
                      days: Number(action.remaining_days || 0),
                    })}</small
                  >
                {:else if action.kind === "payment"}
                  <small>{t("wa_tariff_change_payment_hint")}</small>
                {/if}
              </span>
              {#if actionKey(selectedAction) === actionKey(action)}
                <CheckCircle2 size={18} />
              {/if}
            </button>
          {/each}
        </div>
        {#if selectedAction?.kind === "payment"}
          <PaymentMethodPicker
            {methods}
            {selectedMethod}
            mode={methodsDisplayMode}
            {t}
            onSelect={(id) => (selectedMethod = id)}
          />
        {/if}
        <Button
          class="wide bottom-action payment-submit-button"
          onclick={onContinue}
          disabled={busy || (selectedAction?.kind === "payment" && !methodSelected)}
        >
          {selectedAction?.kind === "payment" ? t("wa_pay") : t("wa_apply")}
          <ArrowRight size={17} />
        </Button>
      {:else}
        <EmptyCard>{t("wa_no_tariff_change_options")}</EmptyCard>
      {/if}
    {:else}
      <EmptyCard>{t("wa_no_tariff_change_options")}</EmptyCard>
    {/if}
  </div>
</Dialog>

<style>
  .tariff-action-card {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    min-width: 0;
    width: 100%;
    gap: 8px;
    padding: 10px;
  }

  .tariff-action-heading {
    display: flex;
    flex-wrap: wrap;
    min-width: 0;
    align-items: center;
    justify-content: space-between;
    gap: 5px;
  }

  .tariff-action-heading strong {
    min-width: 0;
    max-width: 100%;
    flex: 0 1 auto;
    overflow-wrap: anywhere;
  }

  .tariff-action-copy {
    display: flex;
    flex-wrap: wrap;
    min-width: 0;
    align-items: flex-end;
    gap: 4px 8px;
    overflow-wrap: anywhere;
  }

  .tariff-action-copy > small {
    min-width: 0;
    flex: 1 1 12rem;
    line-height: 1.35;
  }

  .tariff-action-meta {
    display: flex;
    min-width: 0;
    flex: 0 1 auto;
    align-items: center;
    gap: 6px;
    max-width: 100%;
    margin-left: auto;
    text-align: right;
  }

  .tariff-action-meta em {
    white-space: normal;
    overflow-wrap: anywhere;
  }
</style>
