<script lang="ts">
  import { onMount } from "svelte";
  import {
    AdminBadge,
    AdminButton,
    AdminPagination,
    AdminTable,
  } from "$components/patterns/admin/index.js";
  import { getAdminApi } from "$lib/admin/context.js";
  import { buildAdminPromosPath, unwrap } from "$lib/webapp/publicApi.js";
  import type { components } from "$lib/api/openapi.generated";

  type Props = { at: (key: string) => string; onOpenPromos: () => void };
  let { at, onOpenPromos }: Props = $props();
  const api = getAdminApi();
  const pageSize = 5;
  let rows = $state<components["schemas"]["PromoOut"][]>([]);
  let total = $state(0);
  let page = $state(0);
  let busy = $state(true);
  let failed = $state(false);
  let generation = 0;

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
      const data = unwrap(await api(buildAdminPromosPath(params)));
      if (current !== generation) return;
      rows = data.promos;
      total = data.total;
      page = index;
    } catch {
      if (current === generation) failed = true;
    } finally {
      if (current === generation) busy = false;
    }
  }

  onMount(() => {
    void load(0);
    return () => {
      generation++;
    };
  });
</script>

<section class="admin-settings-field-group">
  <header class="admin-settings-field-group-head">
    <strong>{at("partner_promo_heading")}</strong>
    <small>{at("promo_partner_hint")}</small>
  </header>
  <div class="partner-promo-list-body">
    {#if failed}
      <p role="alert">{at("load_failed")}</p>
      <AdminButton size="sm" onclick={() => void load(page)}>{at("retry")}</AdminButton>
    {:else if busy}
      <p role="status">{at("loading")}</p>
    {:else if !rows.length}
      <p>{at("partner_promo_empty")}</p>
    {:else}
      <AdminTable minWidth="0">
        <thead
          ><tr
            ><th>{at("promo_code")}</th><th>{at("promo_partner_label")}</th><th
              >{at("promo_effect_discount_title")}</th
            ><th>{at("status")}</th></tr
          ></thead
        >
        <tbody>
          {#each rows as row (row.id)}
            {@const available =
              row.partner_enabled &&
              row.is_active &&
              (!row.valid_until || Date.parse(row.valid_until) > Date.now()) &&
              Number(row.current_activations) < Number(row.max_activations)}
            <tr>
              <td data-label={at("promo_code")}><code>{row.code}</code></td>
              <td data-label={at("promo_partner_label")}>#{row.partner_id}</td>
              <td data-label={at("promo_effect_discount_title")}>{row.discount_percent ?? 0}%</td>
              <td data-label={at("status")}
                ><AdminBadge variant={available ? "success" : "muted"}
                  >{at(available ? "enabled" : "disabled")}</AdminBadge
                ></td
              >
            </tr>
          {/each}
        </tbody>
      </AdminTable>
      {#if total > pageSize}
        <AdminPagination
          {page}
          {total}
          pageCount={Math.ceil(total / pageSize)}
          prevLabel={at("pagination_prev")}
          nextLabel={at("pagination_next")}
          onPrev={() => void load(page - 1)}
          onNext={() => void load(page + 1)}
          onPageChange={(index) => void load(index)}
        />
      {/if}
    {/if}
    <div><AdminButton size="sm" onclick={onOpenPromos}>{at("nav_promos")}</AdminButton></div>
  </div>
</section>

<style>
  .partner-promo-list-body {
    display: grid;
    gap: 12px;
    min-width: 0;
    padding: 12px 14px 14px;
  }
  .partner-promo-list-body p {
    margin: 0;
  }
  .partner-promo-list-body code {
    font-family: var(--font-mono);
    overflow-wrap: anywhere;
  }
</style>
