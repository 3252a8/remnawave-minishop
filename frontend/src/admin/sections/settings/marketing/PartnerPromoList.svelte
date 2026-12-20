<script lang="ts">
  import { getContext, onMount } from "svelte";
  import {
    AdminBadge,
    AdminButton,
    AdminEmptyState,
    AdminEntityLink,
    AdminPagination,
    AdminSortableHeader,
    AdminTable,
    AdminTableSkeleton,
  } from "$components/patterns/admin/index.js";
  import { getAdminApi } from "$lib/admin/context.js";
  import { UserAvatars } from "$lib/admin/userAvatars.svelte";
  import { userDisplayName, userInitials, userSecondaryName } from "$lib/admin/users";
  import type { AdminSortSpec } from "$lib/admin/tableSort.js";
  import { buildAdminPromosPath, unwrap } from "$lib/webapp/publicApi.js";
  import type { components } from "$lib/api/openapi.generated";
  import { ADMIN_COMPOSITION, type AdminCompositionContext } from "../../compositionContext";

  type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
  type Props = { at: Translate; onOpenPromos: () => void };
  let { at, onOpenPromos }: Props = $props();
  const api = getAdminApi();
  // The admin shell shares its user-card opener with nested settings screens.
  const host = getContext<AdminCompositionContext | undefined>(ADMIN_COMPOSITION);
  const avatars = new UserAvatars();
  const pageSize = 5;
  const sortColumns = {
    code: { asc: "code_asc", desc: "code_desc", defaultDirection: "asc" },
    discount: { asc: "effect_asc", desc: "effect_desc", defaultDirection: "desc" },
    activations: { asc: "activations_asc", desc: "activations_desc", defaultDirection: "desc" },
    status: { asc: "status_asc", desc: "status_desc", defaultDirection: "asc" },
  } satisfies Record<string, AdminSortSpec>;
  const layout = { columnWidths: ["24%", "30%", "14%", "14%", "18%"], minWidth: "0" };
  let rows = $state<components["schemas"]["PromoOut"][]>([]);
  let total = $state(0);
  let page = $state(0);
  let sort = $state("");
  let busy = $state(true);
  let loaded = $state(false);
  let failed = $state(false);
  let generation = 0;
  const headers = $derived([
    at("promo_code"),
    at("promo_partner_label"),
    at("promo_effect_discount_title"),
    at("promo_col_activations"),
    at("status"),
  ]);

  async function load(index: number) {
    const current = ++generation;
    busy = true;
    failed = false;
    try {
      const params = new URLSearchParams({
        kind: "partner",
        page: String(index),
        page_size: String(pageSize),
      });
      if (sort) params.set("sort", sort);
      const data = unwrap(await api(buildAdminPromosPath(params)));
      if (current !== generation) return;
      rows = data.promos;
      total = data.total;
      page = index;
      loaded = true;
    } catch {
      if (current === generation) failed = true;
    } finally {
      if (current === generation) busy = false;
    }
  }

  function setSort(next: string) {
    sort = next;
    void load(0);
  }

  onMount(() => {
    void load(0);
    return () => {
      generation++;
    };
  });
</script>

{#snippet sortable(key: keyof typeof sortColumns, label: string)}
  <AdminSortableHeader {label} column={sortColumns[key]} currentSort={sort} {at} onSort={setSort} />
{/snippet}

<section class="admin-settings-field-group">
  <header class="admin-settings-field-group-head">
    <strong>{at("partner_promo_heading")}</strong>
    <small>{at("promo_partner_hint")}</small>
  </header>
  <div class="partner-promo-list-body">
    {#if failed}
      <AdminEmptyState tone="card" role="alert">
        <span>{at("load_failed")}</span>
        <AdminButton size="sm" onclick={() => void load(page)}>{at("retry")}</AdminButton>
      </AdminEmptyState>
    {:else if !loaded}
      <AdminTableSkeleton {headers} rows={3} rowHeight={52} layout="fixed" {...layout} />
    {:else if !rows.length}
      <AdminEmptyState
        title={at("partner_promo_empty")}
        description={at("partner_promo_empty_hint")}
      >
        {#snippet actions()}
          <AdminButton size="sm" onclick={onOpenPromos}>{at("nav_promos")}</AdminButton>
        {/snippet}
      </AdminEmptyState>
    {:else}
      <div class="partner-promo-table" aria-busy={busy}>
        <AdminTable aria-label={at("partner_promo_heading")} layout="fixed" {...layout}>
          <thead
            ><tr
              >{@render sortable("code", headers[0])}<th>{headers[1]}</th>{@render sortable(
                "discount",
                headers[2]
              )}{@render sortable("activations", headers[3])}{@render sortable(
                "status",
                headers[4]
              )}</tr
            ></thead
          >
          <tbody>
            {#each rows as row (row.id)}
              {const available = $derived(
                row.partner_enabled &&
                  row.is_active &&
                  (!row.valid_until || Date.parse(row.valid_until) > Date.now()) &&
                  Number(row.current_activations) < Number(row.max_activations)
              )}
              {const person = $derived(row.partner_user)}
              <tr>
                <td class="admin-cell-primary" data-label={headers[0]}><code>{row.code}</code></td>
                <td class="partner-promo-person" data-label={headers[1]}>
                  {#if person}
                    <!-- The partner as the partners screen shows them: avatar, live name, handle. -->
                    <AdminEntityLink
                      kind="partner"
                      label={userDisplayName(person)}
                      secondary={userSecondaryName(person)}
                      idText={`#${person.user_id}`}
                      initials={userInitials(person)}
                      avatarUrl={avatars.url(person)}
                      title={at("partners_open_user_card")}
                      onclick={host?.onOpenUserCard
                        ? () => host.onOpenUserCard(person.user_id)
                        : undefined}
                    />
                  {:else if row.partner_id}
                    <!-- A partner whose account is gone keeps the label saved on the profile. -->
                    <AdminEntityLink
                      kind="partner"
                      label={row.partner_label || `#${row.partner_id}`}
                      idText={row.partner_label ? `#${row.partner_id}` : ""}
                    />
                  {:else}—{/if}
                </td>
                <td class="partner-promo-number" data-label={headers[2]}
                  >{row.discount_percent ?? 0}%</td
                >
                <td class="partner-promo-number" data-label={headers[3]}
                  >{row.current_activations} / {row.max_activations}</td
                >
                <td data-label={headers[4]}
                  ><AdminBadge variant={available ? "success" : "muted"}
                    >{at(available ? "enabled" : "disabled")}</AdminBadge
                  ></td
                >
              </tr>
            {/each}
          </tbody>
        </AdminTable>
      </div>
      <AdminPagination
        {page}
        {total}
        pageCount={Math.ceil(total / pageSize)}
        disabled={busy}
        pageLabel={at("page_short")}
        ofLabel={at("pagination_of")}
        totalLabel={at("total")}
        jumpLabel={at("page_short")}
        jumpAriaLabel={at("pagination_jump_aria")}
        goLabel={at("pagination_go")}
        prevLabel={at("back")}
        nextLabel={at("next")}
        onPageChange={(index) => void load(index)}
      />
      <div><AdminButton size="sm" onclick={onOpenPromos}>{at("nav_promos")}</AdminButton></div>
    {/if}
  </div>
</section>

<style>
  .partner-promo-list-body {
    display: grid;
    gap: 12px;
    min-width: 0;
    padding: 12px 14px 14px;
  }
  .partner-promo-table {
    min-width: 0;
    transition: opacity 120ms ease;
  }
  .partner-promo-table[aria-busy="true"] {
    opacity: 0.6;
  }
  .partner-promo-list-body code {
    font-family: var(--font-mono);
    overflow-wrap: anywhere;
  }
  .partner-promo-number {
    font-variant-numeric: tabular-nums;
  }
  /* Phone cards: the partner takes the full card width under its label, so the
     name and handle are not squeezed into the value column. */
  @media (max-width: 720px) {
    .partner-promo-table :global(.admin-table tbody td.partner-promo-person[data-label]) {
      grid-template-columns: minmax(0, 1fr);
    }
    .partner-promo-table :global(.admin-table tbody td.partner-promo-person[data-label] > *) {
      grid-column: 1;
    }
  }
</style>
