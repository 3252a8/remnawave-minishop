<script lang="ts">
  import * as Card from "$components/ui/card/index.js";
  import { Input } from "$components/ui/index.js";
  import { Pencil, Plus, Trash2, UsersRound } from "$components/ui/icons.js";
  import {
    AdminBadge,
    AdminButton,
    AdminEmptyState,
    AdminListToolbar,
    AdminSortableHeader,
    AdminTable,
    AdminTableSkeleton,
  } from "$components/patterns/admin/index.js";
  import type { TranslateFn } from "$components/patterns/admin/types";
  import { sortAdminRows, type AdminSortColumn } from "$lib/admin/tableSort.js";
  import type { AudienceCondition } from "./audienceFields";

  type SavedRow = { target: string; name: string; conditions: AudienceCondition[] };
  type SystemRow = { value: string; label: string; group?: string; disabled?: boolean };
  type Props = {
    at: TranslateFn;
    currentLang: string;
    loaded: boolean;
    error: string;
    saved: SavedRow[];
    system: SystemRow[];
    counts: Record<string, number | null>;
    countsLoading: boolean;
    onretry: () => void;
    oncreate: () => void;
    onview: (target: string) => void;
    onedit: (target: string) => void;
    onremove: (target: string) => void;
    onviewsystem: (row: SystemRow) => void;
  };
  let {
    at,
    currentLang,
    loaded,
    error,
    saved,
    system,
    counts,
    countsLoading,
    onretry,
    oncreate,
    onview,
    onedit,
    onremove,
    onviewsystem,
  }: Props = $props();

  let searchText = $state("");
  let savedSort = $state("name_asc");
  let systemSort = $state("");
  const query = $derived(searchText.trim().toLocaleLowerCase(currentLang));
  const numbers = $derived(new Intl.NumberFormat(currentLang));

  const savedColumns = [
    { asc: "name_asc", desc: "name_desc", defaultDirection: "asc", value: (row) => row.name },
    {
      asc: "count_asc",
      desc: "count_desc",
      defaultDirection: "desc",
      value: (row) => counts[row.target] ?? null,
    },
  ] satisfies AdminSortColumn<SavedRow>[];
  const systemColumns = [
    { asc: "name_asc", desc: "name_desc", defaultDirection: "asc", value: (row) => row.label },
    { asc: "group_asc", desc: "group_desc", defaultDirection: "asc", value: (row) => row.group },
    {
      asc: "count_asc",
      desc: "count_desc",
      defaultDirection: "desc",
      value: (row) => counts[row.value] ?? null,
    },
  ] satisfies AdminSortColumn<SystemRow>[];

  const savedRows = $derived(
    sortAdminRows(
      saved.filter((row) => row.name.toLocaleLowerCase(currentLang).includes(query)),
      savedSort,
      savedColumns
    )
  );
  const systemRows = $derived(
    sortAdminRows(
      system.filter((row) =>
        [row.label, row.group ?? ""].some((text) =>
          text.toLocaleLowerCase(currentLang).includes(query)
        )
      ),
      systemSort,
      systemColumns
    )
  );
  const savedLayout = { columnWidths: ["30%", "36%", "14%", "20%"], minWidth: "0" };
  const systemLayout = { columnWidths: ["36%", "30%", "14%", "20%"], minWidth: "0" };
  const savedHeaders = $derived([
    at("audience_name_short"),
    at("audience_conditions"),
    at("audience_recipients"),
    at("actions"),
  ]);
  const systemHeaders = $derived([
    at("audience_name_short"),
    at("audience_type"),
    at("audience_recipients"),
    at("actions"),
  ]);

  function countText(target: string): string {
    const count = counts[target];
    return typeof count === "number" ? numbers.format(count) : "—";
  }
</script>

<div class="audience-catalog">
  <AdminListToolbar
    total={loaded ? savedRows.length + systemRows.length : undefined}
    totalLabel={at("total")}
    columns={1}
    mobileColumns={1}
  >
    {#snippet search()}
      <Input
        type="search"
        aria-label={at("audience_search")}
        placeholder={at("audience_search")}
        bind:value={searchText}
      />
    {/snippet}
  </AdminListToolbar>

  {#if error}
    <AdminEmptyState tone="card" role="alert">
      <span>{error}</span>
      <AdminButton size="sm" onclick={onretry}>{at("retry")}</AdminButton>
    </AdminEmptyState>
  {:else if !loaded}
    <AdminTableSkeleton
      headers={savedHeaders}
      rows={3}
      rowHeight={56}
      actionColumn
      layout="fixed"
      {...savedLayout}
    />
    <AdminTableSkeleton
      headers={systemHeaders}
      rows={6}
      rowHeight={56}
      actionColumn
      layout="fixed"
      {...systemLayout}
    />
  {:else}
    {#if savedRows.length || !query}
      <Card.Root>
        <Card.Header class="admin-cn-card-header--lead">
          <Card.Title class="admin-cn-card-title--section">{at("audience_saved")}</Card.Title>
          <Card.Description>{at("audience_saved_hint")}</Card.Description>
          <Card.Action><AdminBadge>{savedRows.length}</AdminBadge></Card.Action>
        </Card.Header>
        <Card.Content class="admin-cn-card-content--flush">
          {#if savedRows.length}
            <AdminTable aria-label={at("audience_saved")} layout="fixed" {...savedLayout}>
              <thead>
                <tr>
                  <AdminSortableHeader
                    label={savedHeaders[0]}
                    column={savedColumns[0]}
                    currentSort={savedSort}
                    {at}
                    onSort={(next) => (savedSort = next)}
                  />
                  <th scope="col">{savedHeaders[1]}</th>
                  <AdminSortableHeader
                    label={savedHeaders[2]}
                    column={savedColumns[1]}
                    currentSort={savedSort}
                    {at}
                    onSort={(next) => (savedSort = next)}
                  />
                  <th scope="col">{savedHeaders[3]}</th>
                </tr>
              </thead>
              <tbody>
                {#each savedRows as row (row.target)}
                  <tr>
                    <td class="admin-cell-primary" data-label={savedHeaders[0]}>
                      <strong class="audience-name">{row.name}</strong>
                    </td>
                    <td class="admin-cell-wrap" data-label={savedHeaders[1]}>
                      {#if row.conditions.length}
                        <span class="audience-conditions">
                          {row.conditions.map((condition) => condition.value).join(" · ")}
                        </span>
                      {:else}
                        <span class="admin-muted">{at("audience_everyone")}</span>
                      {/if}
                    </td>
                    <td class="audience-count" data-label={savedHeaders[2]}>
                      {countsLoading && counts[row.target] === undefined
                        ? "…"
                        : countText(row.target)}
                    </td>
                    <td class="admin-cell-actions" data-label={savedHeaders[3]}>
                      <div class="audience-row-actions">
                        <AdminButton
                          id={"audience-members-" + row.target}
                          size="sm"
                          onclick={() => onview(row.target)}
                          ><UsersRound size={14} />{at("audience_members")}</AdminButton
                        >
                        <AdminButton
                          id={"audience-edit-" + row.target}
                          size="icon"
                          variant="ghost"
                          aria-label={at("audience_edit_named", { name: row.name })}
                          onclick={() => onedit(row.target)}><Pencil size={15} /></AdminButton
                        >
                        <AdminButton
                          size="icon"
                          variant="ghost"
                          aria-label={at("audience_remove_named", { name: row.name })}
                          onclick={() => onremove(row.target)}><Trash2 size={15} /></AdminButton
                        >
                      </div>
                    </td>
                  </tr>
                {/each}
              </tbody>
            </AdminTable>
          {:else}
            <AdminEmptyState
              title={at("audience_no_saved")}
              description={at("audience_empty_hint")}
            >
              {#snippet actions()}
                <AdminButton size="sm" onclick={oncreate}
                  ><Plus size={14} />{at("audience_new")}</AdminButton
                >
              {/snippet}
            </AdminEmptyState>
          {/if}
        </Card.Content>
      </Card.Root>
    {/if}

    {#if systemRows.length}
      <Card.Root>
        <Card.Header class="admin-cn-card-header--lead">
          <Card.Title class="admin-cn-card-title--section">{at("audience_system")}</Card.Title>
          <Card.Description>{at("audience_system_hint")}</Card.Description>
          <Card.Action><AdminBadge>{systemRows.length}</AdminBadge></Card.Action>
        </Card.Header>
        <Card.Content class="admin-cn-card-content--flush">
          <AdminTable aria-label={at("audience_system")} layout="fixed" {...systemLayout}>
            <thead>
              <tr>
                <AdminSortableHeader
                  label={systemHeaders[0]}
                  column={systemColumns[0]}
                  currentSort={systemSort}
                  {at}
                  onSort={(next) => (systemSort = next)}
                />
                <AdminSortableHeader
                  label={systemHeaders[1]}
                  column={systemColumns[1]}
                  currentSort={systemSort}
                  {at}
                  onSort={(next) => (systemSort = next)}
                />
                <AdminSortableHeader
                  label={systemHeaders[2]}
                  column={systemColumns[2]}
                  currentSort={systemSort}
                  {at}
                  onSort={(next) => (systemSort = next)}
                />
                <th scope="col">{systemHeaders[3]}</th>
              </tr>
            </thead>
            <tbody>
              {#each systemRows as row (row.value)}
                <tr>
                  <td class="admin-cell-primary" data-label={systemHeaders[0]}>
                    <strong class="audience-name">{row.label}</strong>
                  </td>
                  <td data-label={systemHeaders[1]}>
                    <span class="admin-muted">{row.group || "—"}</span>
                  </td>
                  <td class="audience-count" data-label={systemHeaders[2]}>
                    {countsLoading && counts[row.value] === undefined ? "…" : countText(row.value)}
                  </td>
                  <td class="admin-cell-actions" data-label={systemHeaders[3]}>
                    <div class="audience-row-actions">
                      <AdminButton
                        id={"audience-members-" + row.value}
                        size="sm"
                        disabled={row.disabled}
                        onclick={() => onviewsystem(row)}
                        ><UsersRound size={14} />{at("audience_members")}</AdminButton
                      >
                    </div>
                  </td>
                </tr>
              {/each}
            </tbody>
          </AdminTable>
        </Card.Content>
      </Card.Root>
    {/if}

    {#if query && !savedRows.length && !systemRows.length}
      <AdminEmptyState tone="card">
        <span class="admin-muted">{at("audience_no_matches")}</span>
      </AdminEmptyState>
    {/if}
  {/if}
</div>

<style>
  .audience-catalog {
    display: grid;
    gap: 16px;
    min-width: 0;
  }
  .audience-name {
    display: block;
    min-width: 0;
    overflow-wrap: anywhere;
    font-weight: 650;
  }
  .audience-conditions {
    display: block;
    min-width: 0;
    color: var(--admin-muted);
    overflow-wrap: anywhere;
  }
  .audience-count {
    font-variant-numeric: tabular-nums;
  }
  .audience-row-actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: flex-start;
    gap: 6px;
  }
</style>
