<script lang="ts">
  import { AdminPagination, AdminSelect } from "$components/patterns/admin/index.js";
  import type { TranslateFn } from "$components/patterns/admin/types";
  import { USERS_PAGE_SIZES } from "$lib/admin/stores/usersStoreState";

  let {
    at,
    page,
    pageCount,
    pageSize: selectedPageSize,
    total,
    disabled,
    onPageChange,
    onPageSizeChange,
  }: {
    at: TranslateFn;
    page: number;
    pageCount: number;
    pageSize: number;
    total: number;
    disabled: boolean;
    onPageChange: (page: number) => void;
    onPageSizeChange: (size: number) => void;
  } = $props();

  const sizes = USERS_PAGE_SIZES.map((size) => ({ value: String(size), label: String(size) }));
</script>

<AdminPagination
  {page}
  {pageCount}
  {total}
  {disabled}
  pageLabel={at("page_short", {}, "Page")}
  ofLabel={at("pagination_of", {}, "of")}
  totalLabel={at("total", {}, "Total")}
  jumpLabel={at("page_short", {}, "Page")}
  jumpAriaLabel={at("pagination_jump_aria", {}, "Go to page")}
  goLabel={at("pagination_go", {}, "Go")}
  prevLabel={at("back", {}, "Back")}
  nextLabel={at("next", {}, "Next")}
  {onPageChange}
>
  {#snippet pageSize()}
    {#if total > 0}
      <div class="users-page-size">
        <span>{at("users_page_size")}</span>
        <AdminSelect
          value={String(selectedPageSize)}
          items={sizes}
          controlSize="md"
          {disabled}
          ariaLabel={at("users_page_size")}
          onValueChange={(value) => onPageSizeChange(Number(value))}
        />
      </div>
    {/if}
  {/snippet}
</AdminPagination>

<style>
  .users-page-size {
    display: flex;
    align-items: center;
    flex: 0 0 auto;
    margin-inline-start: auto;
    gap: 8px;
    white-space: nowrap;
    color: var(--admin-muted);
    font-size: 12px;
  }

  .users-page-size :global(.admin-select-trigger) {
    width: 66px;
  }
  @container (width <= 320px) {
    .users-page-size > span {
      display: none;
    }
  }
</style>
