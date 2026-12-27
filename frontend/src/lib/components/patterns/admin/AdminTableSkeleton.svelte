<script lang="ts">
  import Skeleton from "$components/ui/skeleton.svelte";
  import AdminTable from "./AdminTable.svelte";

  type Props = {
    headers?: string[];
    rows?: number;
    actionColumn?: boolean;
    widths?: string[];
    columnWidths?: readonly string[];
    class?: string;
    rowHeight?: number;
    preserveRowHeightOnMobile?: boolean;
    appearance?: "admin" | "webapp";
    cards?: boolean;
    layout?: "auto" | "fixed";
    minWidth?: string;
  };

  let {
    headers = [],
    rows = 6,
    actionColumn = false,
    widths = [],
    columnWidths = [],
    class: className = "",
    rowHeight = 48,
    preserveRowHeightOnMobile = false,
    appearance = "admin",
    cards = false,
    layout = "auto",
    minWidth = "760px",
  }: Props = $props();

  const tableClass = $derived(
    [className, preserveRowHeightOnMobile ? "admin-table-skeleton--fixed-mobile-rows" : ""]
      .filter(Boolean)
      .join(" ")
  );

  function widthFor(index: number): string {
    if (widths[index]) return widths[index];
    if (actionColumn && index === headers.length - 1) return "92px";
    if (index === 0) return "48px";
    if (index === headers.length - 1) return "76px";
    return index % 3 === 0 ? "56%" : "72%";
  }
</script>

<AdminTable
  skeleton
  {appearance}
  {cards}
  {layout}
  {minWidth}
  {columnWidths}
  class={tableClass}
  style={`--admin-table-skeleton-row-height:${rowHeight}px`}
>
  <thead>
    <tr>
      {#each headers as header, index (index)}
        <th class={{ "admin-cell-actions": actionColumn && index === headers.length - 1 }}
          >{header}</th
        >
      {/each}
    </tr>
  </thead>
  <tbody>
    {#each Array(rows) as _, rowIndex (rowIndex)}
      <tr>
        {#each headers as _header, colIndex (`${rowIndex}-${colIndex}`)}
          <td
            data-label={_header}
            class={{ "admin-cell-actions": actionColumn && colIndex === headers.length - 1 }}
          >
            <Skeleton variant="line" width={widthFor(colIndex)} />
          </td>
        {/each}
      </tr>
    {/each}
  </tbody>
</AdminTable>
