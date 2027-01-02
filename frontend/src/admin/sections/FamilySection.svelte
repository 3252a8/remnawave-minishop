<script lang="ts">
  import {
    AdminButton,
    AdminEmptyState,
    AdminKpiTile,
    AdminListToolbar,
    AdminPagination,
    AdminPersonCell,
    AdminTable,
  } from "$components/patterns/admin/index.js";
  import Input from "$components/ui/input.svelte";
  import { RefreshCw, UsersRound } from "$components/ui/icons.js";
  import type { components } from "$lib/api/openapi.generated.js";
  import { userDisplayName } from "$lib/admin/users";
  import { unwrap, type ApiClient } from "$lib/webapp/publicApi.js";
  import FamilyMemberCells from "./family/FamilyMemberCells.svelte";

  // Who shares a subscription with whom: one row for every person, the owner once.
  type Family = components["schemas"]["AdminFamilyOut"];
  type Totals = components["schemas"]["AdminFamilyTotalsOut"];
  let {
    api,
    at = (key) => key,
    onOpenUserCard = () => {},
  }: {
    api: ApiClient["api"];
    at?: (key: string, params?: Record<string, unknown>, fallback?: string) => string;
    onOpenUserCard?: (id: number) => void;
  } = $props();

  let families = $state<Family[]>([]);
  let totals = $state<Totals | null>(null);
  let total = $state(0);
  let pageSize = $state(25);
  let page = $state(0);
  let query = $state("");
  let applied = $state("");
  let busy = $state(true);
  let failed = $state(false);
  let request = 0;

  async function load(currentPage: number, currentQuery: string) {
    const current = ++request;
    busy = true;
    failed = false;
    try {
      const result = unwrap(
        await api(`/admin/family?page=${currentPage}&q=${encodeURIComponent(currentQuery)}`)
      );
      if (current !== request) return;
      const last = Math.max(0, Math.ceil(result.total / result.page_size) - 1);
      // The people of this page have left since: the list goes on from the last one there is.
      if (currentPage > last) {
        page = last;
        return;
      }
      families = result.families;
      total = result.total;
      pageSize = result.page_size;
      totals = result.totals;
    } catch {
      if (current === request) failed = true;
    } finally {
      if (current === request) busy = false;
    }
  }
  $effect(() => {
    void load(page, applied);
  });

  const figures = $derived(
    totals
      ? [
          { label: at("family_total_owners"), value: totals.owners },
          { label: at("family_total_active"), value: totals.active },
          { label: at("family_total_invited"), value: totals.invited },
          { label: at("family_total_own"), value: totals.own_subscription },
        ]
      : []
  );
  function ownerNote(family: Family): string {
    if (!family.tariff_title) return at("family_no_subscription");
    const given = family.members.reduce((sum, item) => sum + item.devices, 0);
    const devices = family.capacity
      ? at("family_given", { given, total: family.capacity })
      : at("family_no_device_limit");
    return `${family.tariff_title} · ${devices}`;
  }
</script>

<div class="family-admin">
  {#if figures.length}
    <div class="family-figures">
      {#each figures as figure (figure.label)}
        <AdminKpiTile label={figure.label} value={figure.value} />
      {/each}
    </div>
  {/if}
  <AdminListToolbar
    {total}
    totalLabel={at("family_owners")}
    onsubmit={(event: SubmitEvent) => {
      event.preventDefault();
      page = 0;
      applied = query.trim();
    }}
  >
    {#snippet search()}
      <Input
        class="input"
        type="search"
        bind:value={query}
        placeholder={at("family_search")}
        aria-label={at("family_search")}
      />
    {/snippet}
    {#snippet searchActions()}
      <AdminButton type="submit" variant="default">{at("find")}</AdminButton>
    {/snippet}
    {#snippet actions()}
      <AdminButton variant="ghost" disabled={busy} onclick={() => load(page, applied)}
        ><RefreshCw size={15} />{at("refresh")}</AdminButton
      >
    {/snippet}
  </AdminListToolbar>
  {#if failed}<p class="admin-field-error" role="alert">{at("family_load_failed")}</p>{/if}
  {#if families.length}
    <div aria-busy={busy}>
      <AdminTable class="admin-table-compact" minWidth="760px">
        <thead>
          <tr>
            <th>{at("family_owner")}</th>
            <th>{at("family_person")}</th>
            <th>{at("family_devices")}</th>
            <th>{at("status")}</th>
          </tr>
        </thead>
        <tbody>
          {#each families as family (family.owner.user_id)}
            {#each family.members as member, index (member.id)}
              <tr>
                {#if index === 0}
                  <td rowspan={family.members.length} data-label={at("family_owner")}>
                    <AdminPersonCell
                      user={family.owner}
                      title={at("payments_open_user", {}, "Open user card")}
                      onopen={() => onOpenUserCard(family.owner.user_id)}
                    />
                    <small class="admin-muted">{ownerNote(family)}</small>
                  </td>
                {:else}
                  <!-- A phone draws every row as a card: each one says whose devices these are. -->
                  <td class="family-owner-again" data-label={at("family_owner")}>
                    {userDisplayName(family.owner)}
                  </td>
                {/if}
                <FamilyMemberCells {member} {at} {onOpenUserCard} />
              </tr>
            {/each}
          {/each}
        </tbody>
      </AdminTable>
    </div>
    <AdminPagination
      {page}
      {total}
      pageCount={Math.max(1, Math.ceil(total / pageSize))}
      disabled={busy}
      onPageChange={(value) => (page = value)}
      pageLabel={at("page_short", {}, "Page")}
      ofLabel={at("pagination_of", {}, "of")}
      totalLabel={at("total", {}, "Total")}
      jumpLabel={at("page_short", {}, "Page")}
      jumpAriaLabel={at("pagination_jump_aria", {}, "Go to page")}
      goLabel={at("pagination_go", {}, "Go")}
      prevLabel={at("back", {}, "Back")}
      nextLabel={at("next", {}, "Next")}
    />
  {:else if busy}
    <p class="admin-muted" role="status">{at("loading", {}, "Loading…")}</p>
  {:else if !failed}
    <AdminEmptyState
      tone="card"
      title={at(applied ? "family_not_found" : "family_empty")}
      description={applied ? "" : at("family_empty_hint")}
    >
      {#snippet icon()}<UsersRound size={22} />{/snippet}
    </AdminEmptyState>
  {/if}
</div>

<style>
  .family-admin {
    display: grid;
    min-width: 0;
    gap: 14px;
  }
  .family-figures {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(132px, 100%), 1fr));
    gap: 10px;
  }
  td[rowspan] {
    vertical-align: top;
  }
  td small {
    display: block;
    margin-top: 6px;
  }
  @media (min-width: 721px) {
    .family-owner-again {
      display: none;
    }
  }
</style>
