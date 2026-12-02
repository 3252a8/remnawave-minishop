<script lang="ts">
  import { onMount } from "svelte";
  import { Input } from "$components/ui/index.js";
  import { Tabs } from "$components/ui/primitives.js";
  import {
    AdminBadge,
    AdminButton,
    AdminDashboardGrid,
    AdminDashboardStack,
    AdminEmptyState,
    AdminKpiTile,
    AdminListToolbar,
    AdminPagination,
    AdminSectionHeader,
    AdminSelect,
    AdminTable,
    AdminTableSkeleton,
  } from "$components/patterns/admin/index.js";
  import {
    Activity,
    Radio,
    RefreshCw,
    Server,
    Shield,
    TriangleAlert,
    User,
    Users,
    X,
  } from "$components/ui/icons.js";
  import { unwrap, type ApiClient, type GetResponse } from "../../lib/webapp/publicApi";
  import {
    buildAdminVpnBlocksPath,
    buildAdminVpnBlocksSummaryPath,
  } from "../../lib/webapp/adminDiagnosticsPaths";
  import { adminErrorMessage } from "../../lib/admin/errors.js";
  import {
    buildVpnBlockListParams,
    buildVpnBlockSummaryParams,
    failureStageBadgeVariant,
    formatGeoLocation,
    formatOperatorPrimary,
    formatServerEndpoint,
    type VpnBlockOperatorSummary,
    type VpnBlockReport,
    type VpnBlockServerOperatorSummary,
    type VpnBlockServerSummary,
    type VpnBlockWindowHours,
  } from "../../lib/admin/vpnBlocks";

  type TranslateFn = (key: string, params?: Record<string, unknown>, fallback?: string) => string;
  type AdminApi = ApiClient["api"];
  type SummaryResponse = GetResponse<"/api/admin/diagnostics/vpn-blocks/summary">;
  type ListResponse = GetResponse<"/api/admin/diagnostics/vpn-blocks">;
  type SummaryTab = "matrix" | "servers" | "operators";

  const PAGE_SIZE = 50;

  let {
    api,
    at,
    fmtDate,
    onOpenUserCard = () => {},
  }: {
    api: AdminApi;
    at: TranslateFn;
    fmtDate: (value: string) => string;
    onOpenUserCard?: (userId: number | string | null | undefined) => void;
  } = $props();

  let windowHours = $state<VpnBlockWindowHours>("24");
  let serverAddressInput = $state("");
  let clientAsnInput = $state("");
  let networkTransport = $state("");
  let failureStage = $state("");
  let page = $state(0);
  let summaryTab = $state<SummaryTab>("matrix");

  let loading = $state(false);
  let error = $state("");
  let totalReports = $state(0);
  let uniqueUsers = $state(0);
  let byServer = $state.raw<VpnBlockServerSummary[]>([]);
  let byOperator = $state.raw<VpnBlockOperatorSummary[]>([]);
  let byServerOperator = $state.raw<VpnBlockServerOperatorSummary[]>([]);

  let reports = $state.raw<VpnBlockReport[]>([]);
  let reportsTotal = $state(0);

  let requestSeq = 0;

  const pageCount = $derived(Math.max(1, Math.ceil(reportsTotal / PAGE_SIZE)));

  const windowOptions = $derived([
    { value: "1", label: at("vpn_blocks_window_1h", {}, "Last 1 hour") },
    { value: "6", label: at("vpn_blocks_window_6h", {}, "Last 6 hours") },
    { value: "24", label: at("vpn_blocks_window_24h", {}, "Last 24 hours") },
    { value: "168", label: at("vpn_blocks_window_7d", {}, "Last 7 days") },
    { value: "720", label: at("vpn_blocks_window_30d", {}, "Last 30 days") },
  ]);

  const transportOptions = $derived([
    { value: "", label: at("vpn_blocks_transport_all", {}, "All networks") },
    { value: "cellular", label: at("vpn_blocks_transport_cellular", {}, "Cellular") },
    { value: "wifi", label: at("vpn_blocks_transport_wifi", {}, "Wi-Fi") },
    { value: "ethernet", label: at("vpn_blocks_transport_ethernet", {}, "Ethernet") },
    { value: "other", label: at("vpn_blocks_transport_other", {}, "Other") },
  ]);

  const stageOptions = $derived([
    { value: "", label: at("vpn_blocks_stage_all", {}, "All triggers") },
    {
      value: "post_connect_probe",
      label: at("vpn_blocks_stage_post_connect_probe", {}, "Post-connect"),
    },
    {
      value: "xray_outbound_errors",
      label: at("vpn_blocks_stage_xray_outbound_errors", {}, "Xray errors"),
    },
    { value: "network_change", label: at("vpn_blocks_stage_network_change", {}, "Network change") },
    { value: "tunnel_start", label: at("vpn_blocks_stage_tunnel_start", {}, "Tunnel start") },
  ]);

  const hasActiveFilters = $derived(
    Boolean(serverAddressInput.trim() || clientAsnInput.trim() || networkTransport || failureStage)
  );

  const matrixLayout = {
    columnWidths: ["24%", "20%", "24%", "10%", "10%", "12%"],
    minWidth: "820px",
  };
  const serverLayout = {
    columnWidths: ["36%", "22%", "14%", "12%", "16%"],
    minWidth: "700px",
  };
  const operatorLayout = {
    columnWidths: ["14%", "22%", "24%", "16%", "12%", "12%"],
    minWidth: "780px",
  };
  const reportsLayout = {
    columnWidths: ["14%", "12%", "24%", "26%", "24%"],
    minWidth: "900px",
  };

  const reportHeaders = $derived([
    at("date", {}, "Date"),
    at("user_short", {}, "User"),
    at("vpn_blocks_col_server", {}, "Server"),
    at("vpn_blocks_col_network", {}, "Operator / ISP"),
    at("vpn_blocks_col_failure", {}, "Failure"),
  ]);

  function transportLabel(value: string): string {
    if (value === "cellular") return at("vpn_blocks_transport_cellular", {}, "Cellular");
    if (value === "wifi") return at("vpn_blocks_transport_wifi", {}, "Wi-Fi");
    if (value === "ethernet") return at("vpn_blocks_transport_ethernet", {}, "Ethernet");
    if (value === "other") return at("vpn_blocks_transport_other", {}, "Other");
    return at("vpn_blocks_transport_unknown", {}, "Unknown");
  }

  function stageLabel(value: string): string {
    if (value === "post_connect_probe") {
      return at("vpn_blocks_stage_post_connect_probe", {}, "Post-connect");
    }
    if (value === "xray_outbound_errors") {
      return at("vpn_blocks_stage_xray_outbound_errors", {}, "Xray errors");
    }
    if (value === "network_change") {
      return at("vpn_blocks_stage_network_change", {}, "Network change");
    }
    if (value === "tunnel_start") {
      return at("vpn_blocks_stage_tunnel_start", {}, "Tunnel start");
    }
    return value || "—";
  }

  async function loadAll(): Promise<void> {
    const seq = ++requestSeq;
    loading = true;
    error = "";
    try {
      const summaryParams = buildVpnBlockSummaryParams(windowHours, 50);
      const listParams = buildVpnBlockListParams(
        {
          hours: windowHours,
          serverAddress: serverAddressInput,
          clientAsn: clientAsnInput,
          networkTransport,
          failureStage,
        },
        page,
        PAGE_SIZE
      );
      const [summaryRaw, listRaw] = await Promise.all([
        api(buildAdminVpnBlocksSummaryPath(summaryParams)),
        api(buildAdminVpnBlocksPath(listParams)),
      ]);
      if (seq !== requestSeq) return;
      if (!summaryRaw || summaryRaw.ok !== true) {
        throw new Error(adminErrorMessage(summaryRaw, at, "load_failed"));
      }
      if (!listRaw || listRaw.ok !== true) {
        throw new Error(adminErrorMessage(listRaw, at, "load_failed"));
      }
      const summary = unwrap(summaryRaw as SummaryResponse);
      const list = unwrap(listRaw as ListResponse);

      totalReports = Number(summary.total_reports || 0);
      uniqueUsers = Number(summary.unique_users || 0);
      byServer = summary.by_server || [];
      byOperator = summary.by_operator || [];
      byServerOperator = summary.by_server_operator || [];

      reports = list.reports || [];
      reportsTotal = Number(list.total || 0);
    } catch (err) {
      if (seq !== requestSeq) return;
      error = err instanceof Error ? err.message : String(err || "load_failed");
    } finally {
      if (seq === requestSeq) loading = false;
    }
  }

  function applyFilters(): void {
    page = 0;
    void loadAll();
  }

  function clearFilters(): void {
    serverAddressInput = "";
    clientAsnInput = "";
    networkTransport = "";
    failureStage = "";
    page = 0;
    void loadAll();
  }

  function drillDownServerOperator(row: VpnBlockServerOperatorSummary): void {
    serverAddressInput = row.server_address || "";
    clientAsnInput = row.client_asn || "";
    networkTransport = row.network_transport || "";
    page = 0;
    void loadAll();
  }

  function handleWindowChange(next: string): void {
    windowHours = (next as VpnBlockWindowHours) || "24";
    page = 0;
    void loadAll();
  }

  function handleTransportChange(next: string): void {
    networkTransport = next;
    page = 0;
    void loadAll();
  }

  function handleStageChange(next: string): void {
    failureStage = next;
    page = 0;
    void loadAll();
  }

  onMount(() => {
    void loadAll();
  });
</script>

<AdminDashboardStack>
  <AdminDashboardGrid columns={4}>
    <AdminKpiTile
      label={at("vpn_blocks_kpi_reports", {}, "Block reports")}
      value={totalReports}
      tone={totalReports > 0 ? "warning" : "default"}
      {loading}
    >
      {#snippet icon()}<Shield size={14} />{/snippet}
    </AdminKpiTile>
    <AdminKpiTile
      label={at("vpn_blocks_kpi_users", {}, "Affected users")}
      value={uniqueUsers}
      tone={uniqueUsers > 0 ? "danger" : "default"}
      {loading}
    >
      {#snippet icon()}<Users size={14} />{/snippet}
    </AdminKpiTile>
    <AdminKpiTile
      label={at("vpn_blocks_kpi_servers", {}, "Affected servers")}
      value={byServer.length}
      tone="info"
      {loading}
    >
      {#snippet icon()}<Server size={14} />{/snippet}
    </AdminKpiTile>
    <AdminKpiTile
      label={at("vpn_blocks_kpi_operators", {}, "Operators / ASNs")}
      value={byOperator.length}
      tone="accent"
      {loading}
    >
      {#snippet icon()}<Radio size={14} />{/snippet}
    </AdminKpiTile>
  </AdminDashboardGrid>

  <AdminListToolbar
    total={reportsTotal}
    totalLabel={at("total", {}, "Total")}
    onsubmit={applyFilters}
  >
    {#snippet search()}
      <div class="vpn-blocks-filters">
        <AdminSelect
          value={windowHours}
          items={windowOptions}
          ariaLabel={at("vpn_blocks_window_label", {}, "Time window")}
          onValueChange={handleWindowChange}
        />
        <AdminSelect
          value={networkTransport}
          items={transportOptions}
          ariaLabel={at("vpn_blocks_transport_label", {}, "Network type")}
          onValueChange={handleTransportChange}
        />
        <AdminSelect
          value={failureStage}
          items={stageOptions}
          ariaLabel={at("vpn_blocks_stage_label", {}, "Trigger")}
          onValueChange={handleStageChange}
        />
        <Input
          type="search"
          class="input"
          aria-label={at("vpn_blocks_filter_server", {}, "Server IP or host")}
          placeholder={at("vpn_blocks_filter_server", {}, "Server IP or host")}
          value={serverAddressInput}
          oninput={(e) => (serverAddressInput = (e.currentTarget as HTMLInputElement).value)}
        />
        <Input
          type="search"
          class="input"
          aria-label={at("vpn_blocks_filter_asn", {}, "ASN (e.g. AS8359)")}
          placeholder={at("vpn_blocks_filter_asn", {}, "ASN (e.g. AS8359)")}
          value={clientAsnInput}
          oninput={(e) => (clientAsnInput = (e.currentTarget as HTMLInputElement).value)}
        />
      </div>
    {/snippet}
    {#snippet searchActions()}
      <AdminButton type="submit">{at("apply", {}, "Apply")}</AdminButton>
      {#if hasActiveFilters}
        <AdminButton variant="ghost" onclick={clearFilters}>
          <X size={14} />{at("reset", {}, "Reset")}
        </AdminButton>
      {/if}
    {/snippet}
    {#snippet actions()}
      <AdminButton variant="ghost" disabled={loading} onclick={() => void loadAll()}>
        <RefreshCw size={14} />{at("btn_refresh", {}, "Refresh")}
      </AdminButton>
    {/snippet}
  </AdminListToolbar>

  {#if error}
    <AdminEmptyState tone="card" class="vpn-blocks-error">
      <TriangleAlert size={18} />
      <span>{error}</span>
      <AdminButton variant="ghost" onclick={() => void loadAll()}>
        <RefreshCw size={14} />{at("btn_refresh", {}, "Refresh")}
      </AdminButton>
    </AdminEmptyState>
  {:else}
    <section class="vpn-blocks-panel">
      <AdminSectionHeader
        title={at("vpn_blocks_summary_title", {}, "Block breakdown")}
        description={at(
          "vpn_blocks_summary_desc",
          {},
          "Grouped by unique affected users so carrier or regional RKN blocks surface first"
        )}
      />

      <Tabs.Root
        value={summaryTab}
        onValueChange={(value) => (summaryTab = (value as SummaryTab) || "matrix")}
      >
        <Tabs.List class="admin-tabs-list">
          <Tabs.Trigger value="matrix" class="admin-tabs-trigger">
            {at("vpn_blocks_tab_matrix", {}, "Server × Operator")} ({byServerOperator.length})
          </Tabs.Trigger>
          <Tabs.Trigger value="servers" class="admin-tabs-trigger">
            {at("vpn_blocks_tab_servers", {}, "By server")} ({byServer.length})
          </Tabs.Trigger>
          <Tabs.Trigger value="operators" class="admin-tabs-trigger">
            {at("vpn_blocks_tab_operators", {}, "By operator / ISP")} ({byOperator.length})
          </Tabs.Trigger>
        </Tabs.List>

        <Tabs.Content value="matrix" class="vpn-blocks-tab-body">
          <div class="admin-table-wrap">
            {#if !byServerOperator.length}
              <AdminEmptyState tone="card">
                <span class="admin-muted"
                  >{at("vpn_blocks_empty", {}, "No block reports in this period")}</span
                >
              </AdminEmptyState>
            {:else}
              <AdminTable {...matrixLayout}>
                <thead>
                  <tr>
                    <th>{at("vpn_blocks_col_server", {}, "Server")}</th>
                    <th>{at("vpn_blocks_col_operator", {}, "Operator")}</th>
                    <th>{at("vpn_blocks_col_isp_region", {}, "ISP / ASN & Region")}</th>
                    <th>{at("vpn_blocks_col_users", {}, "Users")}</th>
                    <th>{at("vpn_blocks_col_reports", {}, "Reports")}</th>
                    <th>{at("vpn_blocks_col_last_seen", {}, "Last seen")}</th>
                  </tr>
                </thead>
                <tbody>
                  {#each byServerOperator as row, idx (`${row.server_address}:${row.mcc_mnc}:${row.client_asn}:${idx}`)}
                    <tr
                      class="vpn-blocks-clickable-row"
                      onclick={() => drillDownServerOperator(row)}
                    >
                      <td data-label={at("vpn_blocks_col_server", {}, "Server")}>
                        <div class="vpn-blocks-cell-stack">
                          <span class="vpn-blocks-primary"
                            >{row.server_name || row.server_address || "—"}</span
                          >
                          {#if row.server_address}
                            <span class="vpn-blocks-mono">{row.server_address}</span>
                          {/if}
                        </div>
                      </td>
                      <td data-label={at("vpn_blocks_col_operator", {}, "Operator")}>
                        <div class="vpn-blocks-cell-stack">
                          <AdminBadge variant="muted"
                            >{transportLabel(row.network_transport)}</AdminBadge
                          >
                          <span>{formatOperatorPrimary(row.operator_name, row.mcc_mnc)}</span>
                        </div>
                      </td>
                      <td data-label={at("vpn_blocks_col_isp_region", {}, "ISP / ASN & Region")}>
                        <div class="vpn-blocks-cell-stack">
                          <span class="vpn-blocks-primary">
                            {row.client_isp || row.client_asn || "—"}
                          </span>
                          <span class="vpn-blocks-sub">
                            {[row.client_asn, row.client_region].filter(Boolean).join(" · ") || "—"}
                          </span>
                        </div>
                      </td>
                      <td data-label={at("vpn_blocks_col_users", {}, "Users")}>
                        <AdminBadge variant={row.unique_users >= 3 ? "danger" : "warning"}>
                          {row.unique_users}
                        </AdminBadge>
                      </td>
                      <td data-label={at("vpn_blocks_col_reports", {}, "Reports")}>{row.reports}</td
                      >
                      <td data-label={at("vpn_blocks_col_last_seen", {}, "Last seen")}>
                        {row.last_seen_at ? fmtDate(row.last_seen_at) : "—"}
                      </td>
                    </tr>
                  {/each}
                </tbody>
              </AdminTable>
            {/if}
          </div>
        </Tabs.Content>

        <Tabs.Content value="servers" class="vpn-blocks-tab-body">
          <div class="admin-table-wrap">
            {#if !byServer.length}
              <AdminEmptyState tone="card">
                <span class="admin-muted"
                  >{at("vpn_blocks_empty", {}, "No block reports in this period")}</span
                >
              </AdminEmptyState>
            {:else}
              <AdminTable {...serverLayout}>
                <thead>
                  <tr>
                    <th>{at("vpn_blocks_col_server", {}, "Server")}</th>
                    <th>{at("vpn_blocks_col_protocol", {}, "Protocol")}</th>
                    <th>{at("vpn_blocks_col_users", {}, "Users")}</th>
                    <th>{at("vpn_blocks_col_reports", {}, "Reports")}</th>
                    <th>{at("vpn_blocks_col_last_seen", {}, "Last seen")}</th>
                  </tr>
                </thead>
                <tbody>
                  {#each byServer as row, idx (`${row.server_address}:${row.server_protocol}:${idx}`)}
                    <tr>
                      <td data-label={at("vpn_blocks_col_server", {}, "Server")}>
                        <div class="vpn-blocks-cell-stack">
                          <span class="vpn-blocks-primary"
                            >{row.server_name || row.server_address || "—"}</span
                          >
                          {#if row.server_address}
                            <span class="vpn-blocks-mono">{row.server_address}</span>
                          {/if}
                        </div>
                      </td>
                      <td data-label={at("vpn_blocks_col_protocol", {}, "Protocol")}>
                        <span class="vpn-blocks-mono">
                          {[row.server_protocol, row.server_security].filter(Boolean).join(" / ") ||
                            "—"}
                        </span>
                      </td>
                      <td data-label={at("vpn_blocks_col_users", {}, "Users")}>
                        <AdminBadge variant={row.unique_users >= 3 ? "danger" : "warning"}>
                          {row.unique_users}
                        </AdminBadge>
                      </td>
                      <td data-label={at("vpn_blocks_col_reports", {}, "Reports")}>{row.reports}</td
                      >
                      <td data-label={at("vpn_blocks_col_last_seen", {}, "Last seen")}>
                        {row.last_seen_at ? fmtDate(row.last_seen_at) : "—"}
                      </td>
                    </tr>
                  {/each}
                </tbody>
              </AdminTable>
            {/if}
          </div>
        </Tabs.Content>

        <Tabs.Content value="operators" class="vpn-blocks-tab-body">
          <div class="admin-table-wrap">
            {#if !byOperator.length}
              <AdminEmptyState tone="card">
                <span class="admin-muted"
                  >{at("vpn_blocks_empty", {}, "No block reports in this period")}</span
                >
              </AdminEmptyState>
            {:else}
              <AdminTable {...operatorLayout}>
                <thead>
                  <tr>
                    <th>{at("vpn_blocks_transport_label", {}, "Network")}</th>
                    <th>{at("vpn_blocks_col_operator", {}, "Operator")}</th>
                    <th>{at("vpn_blocks_col_isp_region", {}, "ISP / ASN & Region")}</th>
                    <th>{at("vpn_blocks_col_users", {}, "Users")}</th>
                    <th>{at("vpn_blocks_col_reports", {}, "Reports")}</th>
                    <th>{at("vpn_blocks_col_last_seen", {}, "Last seen")}</th>
                  </tr>
                </thead>
                <tbody>
                  {#each byOperator as row, idx (`${row.network_transport}:${row.mcc_mnc}:${row.client_asn}:${idx}`)}
                    <tr>
                      <td data-label={at("vpn_blocks_transport_label", {}, "Network")}>
                        <AdminBadge variant="muted"
                          >{transportLabel(row.network_transport)}</AdminBadge
                        >
                      </td>
                      <td data-label={at("vpn_blocks_col_operator", {}, "Operator")}>
                        {formatOperatorPrimary(row.operator_name, row.mcc_mnc)}
                      </td>
                      <td data-label={at("vpn_blocks_col_isp_region", {}, "ISP / ASN & Region")}>
                        <div class="vpn-blocks-cell-stack">
                          <span class="vpn-blocks-primary">
                            {row.client_isp || row.client_asn || "—"}
                          </span>
                          <span class="vpn-blocks-sub">
                            {formatGeoLocation(row.client_country, row.client_region)}
                            {row.client_asn ? ` · ${row.client_asn}` : ""}
                          </span>
                        </div>
                      </td>
                      <td data-label={at("vpn_blocks_col_users", {}, "Users")}>
                        <AdminBadge variant={row.unique_users >= 3 ? "danger" : "warning"}>
                          {row.unique_users}
                        </AdminBadge>
                      </td>
                      <td data-label={at("vpn_blocks_col_reports", {}, "Reports")}>{row.reports}</td
                      >
                      <td data-label={at("vpn_blocks_col_last_seen", {}, "Last seen")}>
                        {row.last_seen_at ? fmtDate(row.last_seen_at) : "—"}
                      </td>
                    </tr>
                  {/each}
                </tbody>
              </AdminTable>
            {/if}
          </div>
        </Tabs.Content>
      </Tabs.Root>
    </section>

    <section class="vpn-blocks-panel">
      <AdminSectionHeader
        title={at("vpn_blocks_recent_title", {}, "Recent reports")}
        description={at(
          "vpn_blocks_recent_desc",
          {},
          "Individual events (client IP is resolved to ASN/region and never stored)"
        )}
      />

      <div class="admin-table-wrap">
        {#if loading}
          <AdminTableSkeleton headers={reportHeaders} rows={8} rowHeight={64} {...reportsLayout} />
        {:else if !reports.length}
          <AdminEmptyState tone="card">
            <Activity size={18} />
            <span class="admin-muted"
              >{at("vpn_blocks_empty", {}, "No block reports in this period")}</span
            >
          </AdminEmptyState>
        {:else}
          <AdminTable {...reportsLayout}>
            <thead>
              <tr>
                <th>{at("date", {}, "Date")}</th>
                <th>{at("user_short", {}, "User")}</th>
                <th>{at("vpn_blocks_col_server", {}, "Server")}</th>
                <th>{at("vpn_blocks_col_network", {}, "Operator / ISP")}</th>
                <th>{at("vpn_blocks_col_failure", {}, "Failure")}</th>
              </tr>
            </thead>
            <tbody>
              {#each reports as entry (entry.id)}
                <tr>
                  <td data-label={at("date", {}, "Date")}>
                    {entry.created_at ? fmtDate(entry.created_at) : "—"}
                  </td>
                  <td data-label={at("user_short", {}, "User")}>
                    <span class="vpn-blocks-user">
                      <AdminButton
                        variant="ghost"
                        size="icon"
                        title={at("payments_open_user", {}, "Open user card")}
                        aria-label={at("payments_open_user", {}, "Open user card")}
                        onclick={() => onOpenUserCard(entry.user_id)}
                      >
                        <User size={14} />
                      </AdminButton>
                      <span class="vpn-blocks-mono">ID {entry.user_id}</span>
                    </span>
                  </td>
                  <td data-label={at("vpn_blocks_col_server", {}, "Server")}>
                    <div class="vpn-blocks-cell-stack">
                      <span class="vpn-blocks-primary">
                        {entry.server_name || entry.server_address || "—"}
                      </span>
                      <span class="vpn-blocks-mono">
                        {formatServerEndpoint(entry.server_address, entry.server_port)}
                      </span>
                      <span class="vpn-blocks-sub">
                        {[
                          entry.server_protocol,
                          entry.server_transport,
                          entry.server_security,
                          entry.server_sni,
                        ]
                          .filter(Boolean)
                          .join(" · ") || "—"}
                      </span>
                    </div>
                  </td>
                  <td data-label={at("vpn_blocks_col_network", {}, "Operator / ISP")}>
                    <div class="vpn-blocks-cell-stack">
                      <div class="vpn-blocks-inline">
                        <AdminBadge variant="muted"
                          >{transportLabel(entry.network_transport)}</AdminBadge
                        >
                        {#if entry.operator_name || entry.mcc_mnc}
                          <span>{formatOperatorPrimary(entry.operator_name, entry.mcc_mnc)}</span>
                        {/if}
                      </div>
                      <span class="vpn-blocks-primary">
                        {entry.client_isp || entry.client_asn || "—"}
                      </span>
                      <span class="vpn-blocks-sub">
                        {[
                          entry.client_asn,
                          formatGeoLocation(
                            entry.client_country,
                            entry.client_region,
                            entry.client_city
                          ),
                        ]
                          .filter((part) => part && part !== "—")
                          .join(" · ") || "—"}
                      </span>
                    </div>
                  </td>
                  <td data-label={at("vpn_blocks_col_failure", {}, "Failure")}>
                    <div class="vpn-blocks-cell-stack">
                      <div class="vpn-blocks-inline">
                        <AdminBadge variant={failureStageBadgeVariant(entry.failure_stage)}>
                          {stageLabel(entry.failure_stage)}
                        </AdminBadge>
                        <span class="vpn-blocks-mono">{entry.failure_reason}</span>
                      </div>
                      {#if entry.failure_detail}
                        <span class="vpn-blocks-sub admin-cell-wrap">{entry.failure_detail}</span>
                      {/if}
                      {#if entry.app_version || entry.app_flavor}
                        <span class="vpn-blocks-sub">
                          {[entry.platform, entry.app_version, entry.app_flavor]
                            .filter(Boolean)
                            .join(" · ")}
                        </span>
                      {/if}
                    </div>
                  </td>
                </tr>
              {/each}
            </tbody>
          </AdminTable>
        {/if}
      </div>

      <AdminPagination
        {page}
        {pageCount}
        total={reportsTotal}
        pageLabel={at("page_short", {}, "Page")}
        ofLabel={at("pagination_of", {}, "of")}
        totalLabel={at("total", {}, "Total")}
        jumpLabel={at("page_short", {}, "Page")}
        jumpAriaLabel={at("pagination_jump_aria", {}, "Go to page")}
        goLabel={at("pagination_go", {}, "Go")}
        prevLabel={at("back", {}, "Back")}
        nextLabel={at("next", {}, "Next")}
        onPageChange={(nextPage) => {
          page = nextPage;
          void loadAll();
        }}
      />
    </section>
  {/if}
</AdminDashboardStack>

<style>
  .vpn-blocks-filters {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
    gap: 8px;
    width: 100%;
    min-width: 0;
  }

  .vpn-blocks-panel {
    display: flex;
    flex-direction: column;
    gap: 12px;
    min-width: 0;
  }

  :global(.vpn-blocks-tab-body) {
    margin-top: 10px;
  }

  .vpn-blocks-cell-stack {
    display: grid;
    gap: 2px;
    min-width: 0;
  }

  .vpn-blocks-inline {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
  }

  .vpn-blocks-primary {
    color: var(--admin-text);
    font-weight: 500;
    overflow-wrap: anywhere;
  }

  .vpn-blocks-sub {
    color: var(--admin-muted);
    font-size: 12px;
    line-height: 1.3;
    overflow-wrap: anywhere;
  }

  .vpn-blocks-mono {
    color: var(--admin-dim);
    font-family: var(--font-mono);
    font-size: 12px;
    line-height: 1.3;
    overflow-wrap: anywhere;
  }

  .vpn-blocks-user {
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }

  .vpn-blocks-clickable-row {
    cursor: pointer;
  }

  .vpn-blocks-clickable-row:hover td {
    background: var(--surface-hover);
  }

  :global(.vpn-blocks-error) {
    display: flex;
    align-items: center;
    gap: 10px;
    color: var(--admin-text);
  }
</style>
