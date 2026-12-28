<script lang="ts">
  import { onDestroy, onMount, untrack } from "svelte";
  import { ArrowDownUp, Pencil, SatelliteDish, Smartphone, X } from "$components/ui/icons.js";
  import Slider from "$components/ui/slider.svelte";
  import { formatMoney } from "$lib/webapp/formatters.js";
  import {
    checkoutTariffSummary,
    isStarsPaymentMethod,
    tariffLimitTitle,
    type BillingPlan,
    type TariffLimitFact,
  } from "$lib/webapp/tariffs.js";
  import type {
    CheckoutAddonDefinition,
    CheckoutAddonKind,
    CheckoutAddonSelection,
    Translate,
  } from "$lib/webapp/types.js";
  import { checkoutHaptics } from "$lib/appearance/haptics.js";
  import TariffLimitFacts from "./TariffLimitFacts.svelte";

  let {
    addons = {},
    selection,
    plan = null,
    tariffTitle = "",
    tariffDescription = "",
    method = "",
    currency = "RUB",
    disabled = false,
    animateValues = true,
    expandedByDefault = false,
    showPremium = true,
    showSummary = true,
    t = (key) => key,
    onChange = () => {},
    onInteractionChange = () => {},
  }: {
    addons?: Partial<Record<CheckoutAddonKind, CheckoutAddonDefinition>>;
    selection: CheckoutAddonSelection;
    plan?: BillingPlan | null;
    tariffTitle?: string;
    tariffDescription?: string;
    method?: string;
    currency?: string;
    disabled?: boolean;
    animateValues?: boolean;
    expandedByDefault?: boolean;
    showPremium?: boolean;
    /** Off in a checkout template that shows the chosen limits in a block of their own. */
    showSummary?: boolean;
    t?: Translate;
    onChange?: (kind: CheckoutAddonKind, extraUnits: number) => void;
    onInteractionChange?: (active: boolean) => void;
  } = $props();

  const kinds = $derived<CheckoutAddonKind[]>(
    showPremium ? ["devices", "traffic", "premium_traffic"] : ["devices", "traffic"]
  );
  const description = $derived(String(tariffDescription || plan?.description || "").trim());
  const summary = $derived(checkoutTariffSummary(plan));
  const facts = $derived<TariffLimitFact[]>(
    kinds.map((kind) => ({
      kind,
      label: title(kind),
      known: limitKnown(kind),
      units: totalValue(kind),
      unlimited: limitUnlimited(kind),
      unavailable:
        kind === "premium_traffic" &&
        !definitionFor(kind) &&
        ((plan?.premium_enabled === false &&
          !plan.checkout_addons?.premium_traffic &&
          !addons.premium_traffic) ||
          (limitKnown(kind) && !limitUnlimited(kind) && totalValue(kind) <= 0)),
      adjustable: Boolean(definitionFor(kind)),
    }))
  );
  const hasAdjustableLimits = $derived(
    kinds.some((kind) => Number(addons[kind]?.options?.length || 0) > 1)
  );
  type CardPhase = "compact" | "opening" | "open" | "closing";
  let phase = $state<CardPhase>(untrack(() => expandedByDefault) ? "open" : "compact");
  let phaseTimer: number | undefined;
  let sliderInteracting = $state(false);
  let titleDescriptionWrapped = $state(false);
  let titleLineElement: HTMLElement | undefined;
  let tariffTitleElement: HTMLElement | undefined;
  let tariffDescriptionLineElement = $state<HTMLElement>();
  let tariffDescriptionElement = $state<HTMLElement>();
  let tariffSeparatorElement = $state<HTMLElement>();
  let titleResizeObserver: ResizeObserver | undefined;
  let titleMeasureFrame: number | undefined;
  const editorExpanded = $derived(phase === "opening" || phase === "open");
  const animating = $derived(phase === "opening" || phase === "closing");

  function definitionFor(kind: CheckoutAddonKind): CheckoutAddonDefinition | undefined {
    const definition = addons[kind];
    return definition && definition.options.length > 1 ? definition : undefined;
  }

  // Inside a templated checkout window every new amount ticks.
  const haptics = checkoutHaptics();
  function change(kind: CheckoutAddonKind, value: number) {
    if (value !== selectedUnits(kind)) haptics.selection();
    onChange(kind, value);
  }

  function selectedUnits(kind: CheckoutAddonKind): number {
    if (kind === "devices") return Number(selection.device_count || 0);
    if (kind === "traffic")
      return Number(selection.regular_limit_gb ?? addons[kind]?.base_units ?? 0);
    return Number(selection.premium_limit_gb ?? addons[kind]?.base_units ?? 0);
  }

  function optionFor(kind: CheckoutAddonKind) {
    const definition = definitionFor(kind);
    const selected = selectedUnits(kind);
    return definition?.options?.find(
      (option) =>
        Math.abs(
          Number(kind === "devices" ? option.extra_units || 0 : option.total_units || 0) - selected
        ) < 1e-9
    );
  }

  function totalValue(kind: CheckoutAddonKind): number {
    const definition = definitionFor(kind);
    if (definition) {
      return Number(optionFor(kind)?.total_units ?? definition.base_units ?? 0);
    }
    if (kind === "devices") return summary.devices.units;
    if (kind === "traffic") return summary.traffic.units;
    return summary.premiumTraffic.units;
  }

  function limitKnown(kind: CheckoutAddonKind): boolean {
    if (definitionFor(kind)) return true;
    if (kind === "devices") return summary.devices.known;
    if (kind === "traffic") return summary.traffic.known;
    return summary.premiumTraffic.known;
  }

  function limitUnlimited(kind: CheckoutAddonKind): boolean {
    if (definitionFor(kind)) return false;
    if (kind === "devices") return summary.devices.unlimited;
    if (kind === "traffic") return summary.traffic.unlimited;
    return summary.premiumTraffic.unlimited;
  }

  function trafficStrategy(kind: CheckoutAddonKind): string {
    if (kind === "premium_traffic") {
      return String(
        plan?.premium_traffic_limit_strategy || plan?.traffic_limit_strategy || ""
      ).toUpperCase();
    }
    return String(plan?.traffic_limit_strategy || "").toUpperCase();
  }

  function trafficResetHint(kind: CheckoutAddonKind): string {
    const strategy = trafficStrategy(kind);
    if (strategy.includes("MONTH")) return t("wa_traffic_reset_monthly", {}, "Monthly reset");
    if (strategy.includes("WEEK")) return t("wa_traffic_reset_weekly", {}, "Weekly reset");
    if (strategy.includes("DAY")) return t("wa_traffic_reset_daily", {}, "Daily reset");
    if (strategy.includes("NO_RESET")) return t("wa_traffic_reset_none", {}, "No reset");
    return t("wa_checkout_addon_reset_hint", {}, "Resets with the tariff period");
  }

  function title(kind: CheckoutAddonKind): string {
    return tariffLimitTitle(plan, kind, limitUnlimited(kind), { t });
  }

  function subtitle(kind: CheckoutAddonKind): string {
    const definition = definitionFor(kind);
    if (!definition) {
      if (!limitKnown(kind)) return t("wa_checkout_tariff_not_specified", {}, "Not specified");
      if (limitUnlimited(kind)) return t("wa_checkout_tariff_unlimited", {}, "Unlimited");
      if (kind === "premium_traffic" && totalValue(kind) <= 0) {
        return t("wa_checkout_tariff_not_included", {}, "Not included");
      }
      return t("wa_checkout_addon_included", {}, "Included in the plan");
    }
    const option = optionFor(kind);
    const extra = Number(option?.extra_units || 0);
    if (extra <= 0) {
      return t("wa_checkout_addon_included", {}, "Included in the plan");
    }
    const price = isStarsPaymentMethod(method)
      ? `${Number(option?.stars_price || 0)} ⭐`
      : formatMoney(option?.price || 0, currency);
    return t("wa_checkout_addon_extra_price", { price }, `Add-on: ${price}`);
  }

  /** What the chosen add-ons cost together; empty while nothing extra is chosen. */
  const extraPrice = $derived.by(() => {
    const stars = isStarsPaymentMethod(method);
    const total = kinds.reduce((sum, kind) => {
      const option = optionFor(kind);
      return sum + Number((stars ? option?.stars_price : option?.price) || 0);
    }, 0);
    if (!(total > 0)) return "";
    return stars ? `${total} ⭐` : formatMoney(total, currency);
  });

  // Rendered next to the subtitle separator by the markup, never inside it,
  // so themes keep control over the separator character.
  function subtitleHint(kind: CheckoutAddonKind): string {
    return kind === "devices" ? "" : trafficResetHint(kind);
  }

  function activateEditing(): void {
    if (!hasAdjustableLimits || phase !== "compact") return;
    phase = "opening";
    schedulePhase("open", 290);
  }

  function deactivateEditing(): void {
    if (phase !== "open") return;
    phase = "closing";
    schedulePhase("compact", 340);
  }

  function schedulePhase(nextPhase: CardPhase, duration: number): void {
    window.clearTimeout(phaseTimer);
    const delay = window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : duration;
    phaseTimer = window.setTimeout(() => {
      phase = nextPhase;
      phaseTimer = undefined;
    }, delay);
  }

  function handleSliderInteraction(active: boolean): void {
    if (sliderInteracting === active) return;
    sliderInteracting = active;
    onInteractionChange(active);
  }

  function measureTitleDescriptionFit(): void {
    titleMeasureFrame = undefined;
    if (
      !titleLineElement ||
      !tariffTitleElement ||
      !tariffDescriptionElement ||
      !tariffSeparatorElement
    ) {
      return;
    }
    const titleGap = Number.parseFloat(
      window.getComputedStyle(titleLineElement).getPropertyValue("--checkout-tariff-title-gap")
    );
    const requiredWidth =
      tariffTitleElement.scrollWidth +
      tariffSeparatorElement.scrollWidth +
      tariffDescriptionElement.scrollWidth +
      (Number.isFinite(titleGap) ? titleGap * 2 : 0);
    titleDescriptionWrapped = requiredWidth > titleLineElement.clientWidth + 0.5;
  }

  function scheduleTitleDescriptionMeasurement(): void {
    if (titleMeasureFrame !== undefined) window.cancelAnimationFrame(titleMeasureFrame);
    titleMeasureFrame = window.requestAnimationFrame(measureTitleDescriptionFit);
  }

  onMount(() => {
    titleResizeObserver = new ResizeObserver(scheduleTitleDescriptionMeasurement);
    if (titleLineElement) titleResizeObserver.observe(titleLineElement);
    if (tariffTitleElement) titleResizeObserver.observe(tariffTitleElement);
    if (tariffDescriptionLineElement) titleResizeObserver.observe(tariffDescriptionLineElement);
    if (tariffDescriptionElement) titleResizeObserver.observe(tariffDescriptionElement);
    scheduleTitleDescriptionMeasurement();
  });

  $effect(() => {
    tariffTitle;
    tariffDescription;
    plan?.tariff_name;
    plan?.title;
    plan?.description;
    if (typeof window !== "undefined") scheduleTitleDescriptionMeasurement();
  });

  onDestroy(() => {
    window.clearTimeout(phaseTimer);
    if (titleMeasureFrame !== undefined) window.cancelAnimationFrame(titleMeasureFrame);
    titleResizeObserver?.disconnect();
    if (sliderInteracting) onInteractionChange(false);
  });
</script>

{#snippet limitIcon(kind: CheckoutAddonKind)}
  <span class="checkout-tariff-limit-icon" aria-hidden="true">
    {#if kind === "devices"}
      <Smartphone size={13} strokeWidth={2} />
    {:else if kind === "traffic"}
      <ArrowDownUp size={13} strokeWidth={2} />
    {:else}
      <SatelliteDish size={13} strokeWidth={2} />
    {/if}
  </span>
{/snippet}

{#snippet editorControls()}
  <div class="checkout-tariff-editor-facts">
    {#each kinds as kind (kind)}
      {const definition = $derived(definitionFor(kind))}
      {#if definition}
        <div class="checkout-tariff-editor-fact">
          <div class="checkout-tariff-editor-copy">
            <span class="checkout-tariff-editor-title">
              {@render limitIcon(kind)}
              <span class="checkout-addon-label">{title(kind)}</span>
            </span>
            <small
              >{subtitle(kind)}{#if subtitleHint(kind)}
                <span class="meta-separator" aria-hidden="true"></span>
                {subtitleHint(kind)}{/if}</small
            >
          </div>
          <Slider
            value={selectedUnits(kind)}
            values={definition.options.map((option) =>
              Number(kind === "devices" ? option.extra_units || 0 : option.total_units || 0)
            )}
            ariaLabel={title(kind)}
            {disabled}
            onValueChange={(value) => !disabled && change(kind, value)}
            onInteractionChange={handleSliderInteraction}
          />
        </div>
      {/if}
    {/each}
  </div>

  {#if disabled}
    <small class="checkout-addon-unavailable">
      {t(
        "wa_checkout_addons_method_unavailable",
        {},
        "Choose another payment method to add extras"
      )}
    </small>
  {/if}
{/snippet}

<section
  class={[
    "checkout-tariff-card",
    {
      "has-adjustable-limits": hasAdjustableLimits,
      "is-editing": editorExpanded,
      "is-opening": phase === "opening",
      "is-closing": phase === "closing",
      "is-animating": animating,
    },
  ]}
>
  {#if hasAdjustableLimits && phase === "compact"}
    <button
      class="checkout-tariff-summary-button"
      type="button"
      aria-label={`${t("wa_checkout_tariff_edit", {}, "Change tariff limits")}: ${tariffTitle || plan?.tariff_name || plan?.title || ""}`}
      title={t("wa_checkout_tariff_edit", {}, "Change tariff limits")}
      onclick={activateEditing}
    ></button>
  {/if}

  <header class="checkout-tariff-card-head">
    <span
      class={["checkout-tariff-title-line", { "is-wrapped": titleDescriptionWrapped }]}
      bind:this={titleLineElement}
    >
      <strong bind:this={tariffTitleElement}>
        {tariffTitle || plan?.tariff_name || plan?.title || ""}
      </strong>
      {#if description}
        <span class="checkout-tariff-description-line" bind:this={tariffDescriptionLineElement}>
          <span
            class="checkout-tariff-title-separator"
            aria-hidden="true"
            bind:this={tariffSeparatorElement}
          >
            —
          </span>
          <small bind:this={tariffDescriptionElement}>
            {description}
          </small>
        </span>
      {/if}
    </span>
    {#if hasAdjustableLimits}
      <button
        class={[
          "checkout-tariff-edit checkout-tariff-toggle",
          { "checkout-tariff-close": phase !== "compact" },
        ]}
        type="button"
        aria-label={phase !== "compact"
          ? t("wa_close", {}, "Close")
          : t("wa_checkout_tariff_edit", {}, "Change tariff limits")}
        title={phase !== "compact"
          ? t("wa_close", {}, "Close")
          : t("wa_checkout_tariff_edit", {}, "Change tariff limits")}
        aria-disabled={animating}
        onclick={phase === "compact" ? activateEditing : deactivateEditing}
      >
        {#if phase !== "compact"}
          <X size={14} />
        {:else}
          <Pencil size={14} />
        {/if}
      </button>
    {/if}
  </header>

  {#if showSummary}
    <div class="checkout-tariff-summary-static">
      <TariffLimitFacts
        {facts}
        {animateValues}
        updateIntervalMs={sliderInteracting ? 420 : 0}
        {t}
      />
    </div>
  {:else if extraPrice}
    <!-- The limits are elsewhere in the window; what they add to the price is said here. -->
    <small class="checkout-tariff-extra">{t("wa_co_addon_extra", { price: extraPrice })}</small>
  {/if}

  {#if hasAdjustableLimits}
    <div class="checkout-tariff-editor-mode" aria-hidden={!editorExpanded} inert={!editorExpanded}>
      <div class="checkout-tariff-editor-clip">
        <div class="checkout-tariff-editor-inner">
          {@render editorControls()}
        </div>
      </div>
    </div>
  {/if}
</section>
