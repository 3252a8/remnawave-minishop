<script lang="ts">
  import { onMount } from "svelte";
  import { SvelteSet } from "svelte/reactivity";
  import { getUsersStore } from "$lib/admin/context";
  import { adminErrorMessage } from "$lib/admin/errors";
  import { tariffOptionName } from "$lib/admin/subscriptionPlans";
  import { userDisplayName, userInitials, userSecondaryName } from "$lib/admin/users";
  import type { BulkSelectionUser } from "$lib/admin/stores/usersStoreState";
  import {
    bulkUserActionLabels,
    type BulkUserAction,
    type BulkUserActionResult,
  } from "$lib/admin/stores/usersStoreBulkActions";
  import {
    AdminButton,
    AdminField,
    AdminPagination,
    AdminSelect,
    AdminUserCell,
  } from "$components/patterns/admin/index.js";
  import type { TranslateFn } from "$components/patterns/admin/types";
  import { Checkbox, Input } from "$components/ui/index.js";
  import { ChevronDown, ChevronUp } from "$components/ui/icons.js";
  import Dialog from "$components/ui/dialog.svelte";

  let {
    at,
    currentLang,
    type,
    users,
    onclose,
  }: {
    at: TranslateFn;
    currentLang: string;
    type: BulkUserAction["type"];
    users: readonly BulkSelectionUser[];
    onclose: (results: readonly BulkUserActionResult[]) => void;
  } = $props();

  const store = getUsersStore();
  let gb = $state<string | number>("");
  let days = $state<string | number>("");
  let confirmation = $state<string | number>("");
  let reviewOpen = $derived(type === "delete");
  let reviewPage = $state(0);
  const pageSize = 10;
  const reviewUsers = $derived(users.slice(reviewPage * pageSize, (reviewPage + 1) * pageSize));
  const excluded = new SvelteSet<BulkSelectionUser["user_id"]>();
  const targetCount = $derived(users.length - excluded.size);
  let kind = $state<"regular" | "premium">("regular");
  let tariffKey = $state("");
  let tariffs = $state.raw<Awaited<ReturnType<typeof store.loadBulkTariffs>>>([]);
  let tariffLoading = $state(false);
  let tariffError = $state("");
  let busy = $state(false);
  let results = $state.raw<BulkUserActionResult[]>([]);
  const completed = $derived(results.length > 0 && !busy);
  const applied = $derived(results.filter((result) => result.status === "applied").length);
  const rejected = $derived(results.filter((result) => result.status === "rejected").length);
  const unconfirmed = $derived(results.length - applied - rejected);
  const tariffItems = $derived(
    tariffs.map((tariff) => {
      const name = tariffOptionName(
        { tariff_key: tariff.key, tariff_names: tariff.names ?? {} },
        currentLang
      );
      return {
        value: tariff.key,
        label: tariff.enabled === false ? `${name} (${at("user_tariff_hidden_badge")})` : name,
      };
    })
  );
  const trafficItems = $derived([
    { value: "regular", label: at("user_traffic_grant_kind_regular") },
    { value: "premium", label: at("user_traffic_grant_kind_premium") },
  ]);
  const amount = $derived(Number(gb));
  const validGb = $derived(amount <= 1_000_000 && Math.round(amount * 1024 ** 3) > 0);
  const duration = $derived(Number(days));
  const confirmationWord = $derived(
    type === "reset-trial" ? at("users_bulk_trial_word") : at("users_bulk_delete_word")
  );
  const needsConfirmation = $derived(type === "delete" || type === "reset-trial");
  const confirmationLabel = $derived(
    at("users_bulk_delete_confirmation", { word: confirmationWord })
  );
  const canSubmit = $derived.by(() => {
    if (!targetCount) return false;
    if (needsConfirmation) return String(confirmation).trim().toUpperCase() === confirmationWord;
    switch (type) {
      case "tariff":
        return tariffItems.some((item) => item.value === tariffKey);
      case "traffic-grant":
        return validGb;
      case "extend":
        return Number.isSafeInteger(duration) && duration > 0;
      default:
        return true;
    }
  });
  const userById = $derived(new Map(users.map((user) => [user.user_id, user])));
  const title = $derived(at(bulkUserActionLabels[type]));

  function selectTarget(userId: BulkSelectionUser["user_id"], checked: boolean) {
    if (busy) return;
    if (checked) excluded.delete(userId);
    else excluded.add(userId);
    confirmation = "";
  }

  async function loadTariffs() {
    tariffLoading = true;
    tariffError = "";
    try {
      tariffs = await store.loadBulkTariffs();
    } catch (error) {
      tariffError = adminErrorMessage(error, at, at("load_failed"));
    } finally {
      tariffLoading = false;
    }
  }

  onMount(() => {
    if (type === "tariff") void loadTariffs();
  });

  function close() {
    if (!busy) onclose(results);
  }

  function preventUnload(event: BeforeUnloadEvent) {
    if (busy) event.preventDefault();
  }

  async function submit(event: SubmitEvent) {
    event.preventDefault();
    if (!canSubmit || busy || completed) return;
    let action: BulkUserAction;
    switch (type) {
      case "tariff":
        action = { type, tariffKey };
        break;
      case "traffic-grant":
        action = { type, kind, gb: amount };
        break;
      case "extend":
        action = { type, days: duration };
        break;
      default:
        action = { type };
    }
    busy = true;
    try {
      await store.applyBulkAction(
        action,
        users.filter((user) => !excluded.has(user.user_id)).map((user) => user.user_id),
        (result) => {
          results = [...results, result];
        }
      );
    } finally {
      busy = false;
    }
  }
</script>

<svelte:window onbeforeunload={preventUnload} />

<Dialog
  open
  portal
  class="admin-users-bulk-dialog"
  {title}
  description={at("users_bulk_selected", { count: targetCount })}
  closeLabel={at("close")}
  showCloseButton={!busy}
  focusKey={completed ? "result" : "form"}
  onclose={close}
>
  {#if completed}
    <div class="bulk-result" data-users-bulk-result>
      <p role="status">{at("users_bulk_applied", { count: applied })}</p>
      {#if rejected}
        <p>{at("users_bulk_rejected", { count: rejected })}</p>
      {/if}
      {#if unconfirmed}
        <p>{at("users_bulk_unconfirmed", { count: unconfirmed })}</p>
      {/if}
      {#if rejected || unconfirmed}
        <ul class="bulk-failures">
          {#each results as result (result.userId)}
            {const user = $derived(userById.get(result.userId))}
            {#if result.status !== "applied" && user}
              <li>
                <strong>{userDisplayName(user)}</strong>
                <small>{user.minishop_id || user.user_id}</small>
                <span>
                  {result.status === "rejected"
                    ? adminErrorMessage(result.error, at)
                    : at("users_bulk_check_user")}
                </span>
              </li>
            {/if}
          {/each}
        </ul>
      {/if}
    </div>
  {:else}
    {#if type === "reset-trial"}
      <p class="bulk-warning">{at("users_bulk_trial_hint")}</p>
    {:else if type === "delete"}
      <p class="bulk-warning">{at("users_bulk_delete_hint")}</p>
    {/if}
    <div class="bulk-review">
      <AdminButton
        variant="ghost"
        size="sm"
        aria-expanded={reviewOpen}
        onclick={() => (reviewOpen = !reviewOpen)}
      >
        {at("users_bulk_review")}
        {#if reviewOpen}<ChevronUp size={14} />{:else}<ChevronDown size={14} />{/if}
      </AdminButton>
      {#if reviewOpen}
        <ul class="bulk-targets">
          {#each reviewUsers as user (user.user_id)}
            {const id = $derived(String(user.minishop_id || user.user_id))}
            <li>
              <Checkbox
                ariaLabel={at("users_bulk_select_user", {
                  user: `${userDisplayName(user)} · ${id}`,
                })}
                checked={!excluded.has(user.user_id)}
                disabled={busy}
                onCheckedChange={(checked) => selectTarget(user.user_id, checked)}
              />
              <AdminUserCell
                name={userDisplayName(user)}
                secondary={userSecondaryName(user)}
                idText={id}
                initials={userInitials(user)}
              />
            </li>
          {/each}
        </ul>
        {#if users.length > pageSize}
          <AdminPagination
            page={reviewPage}
            pageCount={Math.ceil(users.length / pageSize)}
            pageLabel={at("page_short")}
            ofLabel={at("pagination_of")}
            prevLabel={at("back")}
            nextLabel={at("next")}
            jumpLabel={at("page_short")}
            jumpAriaLabel={at("pagination_jump_aria")}
            goLabel={at("pagination_go")}
            onPageChange={(page) => (reviewPage = page)}
          />
        {/if}
      {/if}
    </div>
    <form id="admin-users-bulk-form" class="bulk-form" onsubmit={submit}>
      {#if type === "tariff"}
        <p>{at("users_bulk_tariff_hint")}</p>
        {#if tariffLoading}
          <p role="status">{at("loading")}</p>
        {:else if tariffError}
          <p role="alert">{tariffError}</p>
          <AdminButton onclick={loadTariffs}>{at("users_bulk_reload_tariffs")}</AdminButton>
        {:else if !tariffItems.length}
          <p>{at("users_bulk_no_tariffs")}</p>
        {:else}
          <AdminField label={at("user_tariff_select_label")}>
            <AdminSelect
              items={tariffItems}
              value={tariffKey}
              placeholder={at("user_tariff_select_placeholder")}
              ariaLabel={at("user_tariff_select_label")}
              disabled={busy}
              onValueChange={(value) => (tariffKey = value)}
            />
          </AdminField>
        {/if}
      {:else if type === "traffic-grant"}
        <p>{at("users_bulk_traffic_hint")}</p>
        <AdminField label={at("user_traffic_grant_kind")}>
          <AdminSelect
            items={trafficItems}
            value={kind}
            ariaLabel={at("user_traffic_grant_kind")}
            disabled={busy}
            onValueChange={(value) => (kind = value === "premium" ? "premium" : "regular")}
          />
        </AdminField>
        <AdminField label={at("user_traffic_grant_gb")}>
          <Input
            type="number"
            min="0"
            max="1000000"
            step="any"
            placeholder="0"
            disabled={busy}
            aria-label={at("user_traffic_grant_gb")}
            bind:value={gb}
          />
        </AdminField>
      {:else if type === "extend"}
        <p>{at("users_bulk_extend_hint")}</p>
        <AdminField label={at("users_bulk_extend_days")}>
          <Input
            type="number"
            min="1"
            step="1"
            disabled={busy}
            aria-label={at("users_bulk_extend_days")}
            bind:value={days}
          />
        </AdminField>
      {:else if type === "traffic-reset"}
        <p>{at("users_bulk_reset_hint")}</p>
      {:else if type === "subscription-reissue"}
        <p>{at("user_subscription_reissue_confirm_subtitle")}</p>
      {:else if needsConfirmation}
        <AdminField label={confirmationLabel}>
          <Input
            autocomplete="off"
            spellcheck={false}
            disabled={busy}
            aria-label={confirmationLabel}
            bind:value={confirmation}
          />
        </AdminField>
      {/if}
      {#if busy}
        <p role="status"
          >{at("users_bulk_progress", { done: results.length, total: targetCount })}</p
        >
      {/if}
    </form>
  {/if}
  {#snippet footer()}
    <div class="bulk-dialog-actions">
      <AdminButton onclick={close} disabled={busy}>
        {completed ? at("close") : at("cancel")}
      </AdminButton>
      {#if !completed}
        <AdminButton
          type="submit"
          form="admin-users-bulk-form"
          variant={needsConfirmation ? "danger" : "primary"}
          disabled={!canSubmit || busy}
        >
          {type === "delete" ? at("users_bulk_delete_submit", { count: targetCount }) : title}
        </AdminButton>
      {/if}
    </div>
  {/snippet}
</Dialog>

<style>
  :global(.admin-users-bulk-dialog) {
    width: min(100%, 440px);
  }

  .bulk-form,
  .bulk-result,
  .bulk-failures {
    display: grid;
    gap: 12px;
    min-width: 0;
  }

  p,
  .bulk-failures {
    margin: 0;
  }

  .bulk-warning,
  .bulk-review {
    margin-bottom: 12px;
  }

  .bulk-targets {
    display: grid;
    gap: 10px;
    margin: 12px 0;
    padding: 0;
    list-style: none;
  }

  .bulk-targets li {
    position: relative;
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    gap: 10px;
    align-items: center;
  }

  /* Keep the compact checkbox while making the whole identity a tap target. */
  .bulk-targets :global(.ui-checkbox)::before {
    position: absolute;
    inset: -4px 0;
    content: "";
  }

  .bulk-form p,
  .bulk-failures small {
    color: var(--admin-muted);
  }

  .bulk-failures {
    padding: 0;
    list-style: none;
  }

  .bulk-failures li {
    display: grid;
    gap: 4px;
    padding-block-start: 10px;
    border-top: 1px solid var(--admin-border);
    overflow-wrap: anywhere;
  }

  .bulk-dialog-actions {
    display: flex;
    justify-content: flex-end;
    flex-wrap: wrap;
    gap: 8px;
  }
</style>
