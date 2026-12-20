<script lang="ts">
  import {
    AdminCombobox,
    AdminField,
    AdminFormGrid,
    AdminSelect,
  } from "$components/patterns/admin/index.js";
  import { Checkbox } from "$components/ui";
  import { Info, TriangleAlert } from "$components/ui/icons.js";
  import type { BannerActionDraft } from "$lib/admin/bannerAction";
  import { getAdminApi } from "$lib/admin/context";
  import {
    formatAdminPromoEffect,
    formatAdminPromoEligibility,
  } from "$lib/admin/promoEffectDisplay.js";
  import type { components } from "$lib/api/openapi.generated";
  import { buildAdminPromoOptionsPath, buildAdminPromosPath, unwrap } from "$lib/webapp/publicApi";
  import type { Translate } from "$lib/webapp/types";

  type Promo = components["schemas"]["PromoOut"];
  type Props = {
    at: Translate;
    action: BannerActionDraft;
    disabled?: boolean;
    onchange: (value: BannerActionDraft) => void;
  };
  let { at, action, disabled = false, onchange }: Props = $props();
  const api = getAdminApi();

  let options = $state<{ value: string; label: string }[]>([]),
    optionsLoading = $state(false),
    optionsLoaded = $state(false);
  let details = $state<Promo | null | undefined>(undefined);
  let detailsFor = "";

  function update(change: Partial<BannerActionDraft>) {
    onchange({ ...action, ...change });
  }

  // Shared codes only: a personal code is refused on save (anyone sees the banner).
  async function loadOptions(query = "") {
    optionsLoading = true;
    try {
      const params = query.trim() ? new URLSearchParams({ query: query.trim() }) : undefined;
      const result = unwrap(await api(buildAdminPromoOptionsPath(params)));
      options = ("promos" in result ? result.promos : [])
        .filter((promo) => promo.user_id == null && promo.code)
        .map((promo) => ({
          value: promo.code,
          label:
            promo.max_activations > 0
              ? `${promo.code} · ${promo.current_activations}/${promo.max_activations}`
              : promo.code,
        }));
    } catch {
      options = [];
    } finally {
      optionsLoading = false;
      optionsLoaded = true;
    }
  }

  // The chosen code's effect and conditions, for the line under the picker.
  async function loadDetails(code: string) {
    detailsFor = code;
    details = undefined;
    if (!code) return;
    try {
      const params = new URLSearchParams({ search: code, page_size: "20" });
      const result = unwrap(await api(buildAdminPromosPath(params)));
      if (detailsFor !== code) return;
      details =
        (result.promos || []).find((promo) => promo.code === code) ??
        (result.promos || []).find((promo) => promo.code === code.toUpperCase()) ??
        null;
    } catch {
      if (detailsFor === code) details = undefined;
    }
  }

  $effect(() => {
    if (action.kind === "checkout_promo" && !optionsLoaded && !optionsLoading) void loadOptions();
  });
  $effect(() => {
    const code = action.kind === "checkout_promo" ? action.promoCode.trim() : "";
    if (code !== detailsFor) void loadDetails(code);
  });

  const warning = $derived.by(() => {
    if (!details) return "";
    if (!details.is_active) return at("banners_action_inactive");
    if (details.valid_until && new Date(details.valid_until).getTime() <= Date.now())
      return at("banners_action_expired");
    if (details.max_activations > 0 && details.current_activations >= details.max_activations)
      return at("banners_action_exhausted", {
        current: details.current_activations,
        max: details.max_activations,
      });
    return "";
  });
  const period = $derived.by(() => {
    if (!details) return "";
    if (details.exact_subscription_days)
      return at("banners_action_period_exact", { days: details.exact_subscription_days });
    const minDays =
      details.min_subscription_days ??
      (details.min_subscription_months ? details.min_subscription_months * 30 : null);
    if (minDays) return at("banners_action_period_min", { days: minDays });
    return at("banners_action_period_any");
  });
  const summary = $derived.by(() => {
    if (!details) return "";
    const eligibility = formatAdminPromoEligibility(details, at);
    return [formatAdminPromoEffect(details, at), eligibility === "—" ? "" : eligibility]
      .filter(Boolean)
      .join(" · ");
  });
</script>

<div class="banner-action">
  <AdminFormGrid>
    <AdminField label={at("banners_action")}>
      <AdminSelect
        value={action.kind || "none"}
        ariaLabel={at("banners_action")}
        {disabled}
        items={[
          { value: "none", label: at("banners_action_none") },
          { value: "checkout_promo", label: at("banners_action_checkout_promo") },
        ]}
        onValueChange={(value) => update({ kind: value === "checkout_promo" ? value : "" })}
      />
    </AdminField>
    {#if action.kind === "checkout_promo"}
      <AdminField label={at("banners_action_code")}>
        <AdminCombobox
          value={action.promoCode}
          items={options}
          {disabled}
          placeholder={at("broadcast_button_promo_search")}
          ariaLabel={at("banners_action_code")}
          loading={optionsLoading || !optionsLoaded}
          loadingMessage={at("broadcast_button_promo_loading")}
          emptyMessage={at("broadcast_button_promo_no_matches")}
          maxLength={100}
          onValueChange={(value) => update({ promoCode: value })}
          onInputChange={(value) => void loadOptions(value)}
        />
      </AdminField>
    {/if}
  </AdminFormGrid>
  {#if action.kind === "checkout_promo"}
    {#if details === null}
      <p class="banner-action-note is-warning" role="status">
        <TriangleAlert size={15} aria-hidden="true" />{at("banners_action_not_found")}
      </p>
    {:else if details}
      <p class={["banner-action-note", { "is-warning": !!warning }]} role="status">
        {#if warning}<TriangleAlert size={15} aria-hidden="true" />{:else}<Info
            size={15}
            aria-hidden="true"
          />{/if}
        <span><strong>{summary}</strong> {warning || period}</span>
      </p>
    {/if}
    <label class="banner-action-hide">
      <Checkbox
        checked={action.hideUnavailable}
        {disabled}
        onCheckedChange={(value) => update({ hideUnavailable: value })}
      />
      <span>{at("banners_action_hide")}<small>{at("banners_action_hide_hint")}</small></span>
    </label>
  {/if}
</div>

<style>
  .banner-action {
    display: grid;
    gap: 12px;
    min-width: 0;
  }
  .banner-action-note {
    display: flex;
    gap: 8px;
    align-items: flex-start;
    margin: 0;
    padding: 10px 12px;
    border: 1px solid var(--admin-border, var(--border));
    border-radius: 8px;
    color: var(--admin-muted, var(--muted));
    font-size: 13px;
    line-height: 1.45;
  }
  .banner-action-note :global(svg) {
    flex: none;
    margin-top: 2px;
    color: var(--success);
  }
  .banner-action-note strong {
    color: var(--admin-text, var(--text));
    font-weight: 600;
  }
  .banner-action-note.is-warning :global(svg) {
    color: var(--warning);
  }
  .banner-action-hide {
    display: flex;
    gap: 8px;
    align-items: flex-start;
  }
  .banner-action-hide small {
    display: block;
    margin-top: 2px;
    color: var(--admin-muted, var(--muted));
    font-size: 12px;
  }
</style>
