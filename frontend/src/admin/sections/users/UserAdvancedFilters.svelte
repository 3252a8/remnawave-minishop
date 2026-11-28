<script lang="ts">
  import { untrack, type Snippet } from "svelte";
  import Dialog from "$components/ui/dialog.svelte";
  import { DateInput, Input } from "$components/ui/index.js";
  import { AdminButton, AdminField, AdminSelect } from "$components/patterns/admin/index.js";
  import type { TranslateFn } from "$components/patterns/admin/types";
  import {
    normalizeUsersAdvancedFilters,
    USER_DATE_RANGES,
    type UsersAdvancedFilters,
  } from "$lib/admin/usersRouteFilters";

  let {
    at,
    currentLang,
    squadItems,
    squadLoading,
    initialFilters,
    activeUsersFilterCount,
    basicFilters,
    activeChips,
    onreset,
    onapply,
    onclose,
  }: {
    at: TranslateFn;
    currentLang: string;
    squadItems: { value: string; label: string }[];
    squadLoading: boolean;
    initialFilters: UsersAdvancedFilters;
    activeUsersFilterCount: number;
    basicFilters: Snippet;
    activeChips: Snippet;
    onreset: () => void;
    onapply: (filters: UsersAdvancedFilters) => void;
    onclose: () => void;
  } = $props();

  let draft = $state({ ...untrack(() => initialFilters) });
  const invalidDates = $derived(
    USER_DATE_RANGES.some(({ from, to }) => {
      const first = draft[from];
      const last = draft[to];
      return Boolean(first && last && first > last);
    })
  );
</script>

<Dialog
  open
  class="admin-dialog admin-users-filter-dialog"
  title={at("users_filters_title", {}, "User filters")}
  description={at(
    "users_filters_description",
    {},
    "Refine the user list without leaving the table."
  )}
  closeLabel={at("close_menu", {}, "Close menu")}
  {onclose}
>
  <div class="admin-users-filter-sheet-body">
    <div class="admin-users-filter-fields admin-users-filter-fields-sheet">
      {@render basicFilters()}
    </div>
    {#each USER_DATE_RANGES as range (range.title)}
      <fieldset class="advanced-filter-group">
        <legend>{at(range.title)}</legend>
        <div class="advanced-filter-fields">
          {#each [range.from, range.to] as key (key)}
            <AdminField label={at(`users_advanced_${key}`)}>
              <DateInput
                value={draft[key] ?? ""}
                ariaLabel={at(`users_advanced_${key}`)}
                locale={currentLang}
                clearLabel={at("ads_clear_date")}
                min={key === range.to ? (draft[range.from] ?? "") : ""}
                onValueChange={(value) => (draft[key] = value)}
              />
            </AdminField>
          {/each}
        </div>
      </fieldset>
    {/each}
    <div class="advanced-filter-fields">
      <AdminField label={at("users_advanced_payments")}>
        <AdminSelect
          value={draft.payments || "all"}
          items={[
            { value: "all", label: at("filter_all") },
            { value: "paid", label: at("users_advanced_paid") },
            { value: "unpaid", label: at("users_advanced_unpaid") },
          ]}
          ariaLabel={at("users_advanced_payments")}
          onValueChange={(value) => (draft.payments = value === "all" ? "" : value)}
        />
      </AdminField>
      <AdminField label={at("users_advanced_squad")}>
        <AdminSelect
          value={draft.squad || "all"}
          items={[{ value: "all", label: at("filter_all") }, ...squadItems]}
          disabled={squadLoading}
          ariaLabel={at("users_advanced_squad")}
          onValueChange={(value) => (draft.squad = value === "all" ? "" : value)}
        />
      </AdminField>
    </div>
    <fieldset class="advanced-filter-group">
      <legend>{at("users_advanced_connection")}</legend>
      <div class="advanced-filter-fields">
        {#each ["platform", "device", "client"] as const as key (key)}
          <AdminField label={at(`users_advanced_${key}`)}>
            <Input
              aria-label={at(`users_advanced_${key}`)}
              placeholder={at(`users_advanced_${key}_example`)}
              maxlength={128}
              value={draft[key] ?? ""}
              oninput={(event) => (draft[key] = event.currentTarget.value)}
            />
          </AdminField>
        {/each}
      </div>
    </fieldset>
    {#if invalidDates}<p role="alert">{at("invalid_users_filters")}</p>{/if}
    {@render activeChips()}
    <div class="admin-users-filter-sheet-actions">
      <AdminButton
        variant="ghost"
        disabled={activeUsersFilterCount === 0 &&
          !Object.keys(normalizeUsersAdvancedFilters(draft)).length}
        onclick={() => {
          draft = {};
          onreset();
        }}
      >
        {at("reset", {}, "Reset")}
      </AdminButton>
      <AdminButton
        variant="primary"
        disabled={invalidDates}
        onclick={() => {
          onapply(normalizeUsersAdvancedFilters(draft));
          onclose();
        }}
      >
        {at("done", {}, "Done")}
      </AdminButton>
    </div>
  </div>
</Dialog>

<style>
  .admin-users-filter-fields-sheet,
  .admin-users-filter-sheet-body {
    display: grid;
    gap: 12px;
  }

  .admin-users-filter-sheet-actions {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    gap: 8px;
    padding-top: 2px;
  }

  :global(.admin-users-filter-dialog) {
    width: min(100%, 600px);
  }

  .admin-users-filter-fields-sheet {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  @media (max-width: 720px) {
    :global(.dialog:has(.admin-users-filter-dialog)) {
      align-items: end;
      padding: max(12px, var(--content-safe-area-top)) var(--content-safe-area-right)
        var(--content-safe-area-bottom) var(--content-safe-area-left);
    }

    :global(.admin-users-filter-dialog) {
      width: 100%;
      max-height: min(82dvh, 620px, var(--dialog-available-height));
      padding: 16px;
      border-right: 0;
      border-bottom: 0;
      border-left: 0;
      border-radius: 18px 18px 0 0;
    }
  }

  .advanced-filter-group {
    min-width: 0;
    margin: 0;
    padding: 0;
    border: 0;
  }

  .advanced-filter-group legend {
    margin-bottom: 8px;
    color: var(--admin-text);
    font-size: 13px;
    font-weight: 650;
  }

  .advanced-filter-fields {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }
</style>
