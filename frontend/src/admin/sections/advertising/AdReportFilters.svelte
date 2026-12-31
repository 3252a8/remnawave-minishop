<script lang="ts">
  import { untrack } from "svelte";
  import { MediaQuery } from "svelte/reactivity";
  import { DateInput, Input } from "$components/ui/index.js";
  import Dialog from "$components/ui/dialog.svelte";
  import { Sliders } from "$components/ui/icons.js";
  import {
    AdminButton,
    AdminField,
    AdminListToolbar,
    AdminSelect,
  } from "$components/patterns/admin/index.js";
  import {
    NO_AD_REPORT_FILTERS,
    countAdReportFilters,
    type AdDetail,
    type AdReportFilters,
    type Translate,
  } from "./types";

  type Props = {
    /** Filters of the report on screen; edits stay in the form until applied. */
    applied: AdReportFilters;
    links: AdDetail["links"];
    busy?: boolean;
    at: Translate;
    onapply: (filters: AdReportFilters) => void;
  };
  let { applied, links, busy = false, at, onapply }: Props = $props();

  // Seven fields fill a phone screen, so there they open from a button.
  const phone = new MediaQuery("max-width: 720px", false);
  let draft = $state(untrack(() => ({ ...applied })));
  let open = $state(false);
  const activeCount = $derived(countAdReportFilters(applied));

  function apply(): void {
    open = false;
    onapply({ ...draft });
  }

  function reset(): void {
    draft = { ...NO_AD_REPORT_FILTERS };
    apply();
  }

  function dismiss(): void {
    open = false;
    draft = { ...applied };
  }
</script>

{#snippet fields()}
  <AdminField label={at("ads_period_mode")}
    ><AdminSelect
      bind:value={draft.periodMode}
      items={[
        { value: "events", label: at("ads_events_period") },
        { value: "cohort", label: at("ads_cohort_period") },
      ]}
      ariaLabel={at("ads_period_mode")}
    /></AdminField
  >
  <AdminField label={at("ads_period_start")}
    ><DateInput
      bind:value={draft.start}
      ariaLabel={at("ads_period_start")}
      locale={at("ads_calendar_locale")}
      clearLabel={at("ads_clear_date")}
    /></AdminField
  >
  <AdminField label={at("ads_period_end")}
    ><DateInput
      bind:value={draft.end}
      ariaLabel={at("ads_period_end")}
      locale={at("ads_calendar_locale")}
      clearLabel={at("ads_clear_date")}
    /></AdminField
  >
  <AdminField label={at("ads_link")}
    ><AdminSelect
      bind:value={draft.link}
      items={[
        { value: "", label: at("ads_all") },
        ...links.map((link) => ({ value: String(link.id), label: link.label || link.code })),
      ]}
      ariaLabel={at("ads_link")}
    /></AdminField
  >
  <AdminField label={at("ads_evidence")}
    ><AdminSelect
      bind:value={draft.evidence}
      items={[
        "",
        "tagged_link",
        "operator_utm_mapping",
        "promo_code",
        "legacy_bot_start",
        "unknown",
      ].map((value) => ({ value, label: value ? at(`ads_${value}`) : at("ads_all") }))}
      ariaLabel={at("ads_evidence")}
    /></AdminField
  >
  <AdminField label={at("ads_channel")}
    ><AdminSelect
      bind:value={draft.channel}
      items={["", "web", "bot", "telegram", "miniapp"].map((value) => ({
        value,
        label: value ? at(`ads_${value}`) : at("ads_all"),
      }))}
      ariaLabel={at("ads_channel")}
    /></AdminField
  >
  <AdminField label={at("ads_currency")}
    ><Input bind:value={draft.currency} placeholder="RUB / XTR / TON" maxlength={8} /></AdminField
  >
{/snippet}

{#snippet buttons()}
  <AdminButton variant="primary" type="submit" disabled={busy}
    >{at("ads_apply_filters")}</AdminButton
  ><AdminButton disabled={busy} onclick={reset}>{at("reset_filters")}</AdminButton>
{/snippet}

{#if phone.current}
  <div class="ad-filters-open">
    <AdminButton
      variant={activeCount ? "primary" : "default"}
      aria-haspopup="dialog"
      aria-expanded={open}
      onclick={() => (open = true)}
    >
      <Sliders size={15} />{activeCount
        ? at("users_filters_count", { count: activeCount })
        : at("filters")}
    </AdminButton>
  </div>
  <Dialog
    {open}
    title={at("filters")}
    closeLabel={at("close")}
    onclose={dismiss}
    class="admin-dialog"
  >
    <form
      class="ad-filters-form"
      onsubmit={(event) => {
        event.preventDefault();
        apply();
      }}
    >
      {@render fields()}
      <div class="ad-filters-buttons">{@render buttons()}</div>
    </form>
  </Dialog>
{:else}
  <AdminListToolbar columns={4} onsubmit={apply} filters={fields} actions={buttons} />
{/if}

<style>
  .ad-filters-open {
    display: grid;
    min-width: 0;
  }
  .ad-filters-form {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    align-items: end;
    gap: 12px;
    min-width: 0;
  }
  /* The report mode is a phrase; the other six fields go in pairs. */
  .ad-filters-form > :global(:first-child),
  .ad-filters-buttons {
    grid-column: 1 / -1;
  }
  .ad-filters-buttons {
    display: grid;
    grid-template-columns: inherit;
    gap: inherit;
  }
</style>
