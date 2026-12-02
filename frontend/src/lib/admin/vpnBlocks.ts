import type { components } from "../api/openapi.generated";

export type VpnBlockReport = components["schemas"]["VpnBlockReportOut"];
export type VpnBlockServerSummary = components["schemas"]["VpnBlockServerSummaryOut"];
export type VpnBlockOperatorSummary = components["schemas"]["VpnBlockOperatorSummaryOut"];
export type VpnBlockServerOperatorSummary =
  components["schemas"]["VpnBlockServerOperatorSummaryOut"];

export type VpnBlockWindowHours = "1" | "6" | "24" | "168" | "720";

export type VpnBlockFilters = {
  hours: VpnBlockWindowHours;
  serverAddress: string;
  clientAsn: string;
  networkTransport: string;
  failureStage: string;
};

export function buildVpnBlockListParams(
  filters: VpnBlockFilters,
  page: number,
  pageSize: number
): URLSearchParams {
  const params = new URLSearchParams({
    hours: filters.hours,
    limit: String(pageSize),
    offset: String(Math.max(0, page) * pageSize),
  });
  const serverAddress = filters.serverAddress.trim();
  const clientAsn = filters.clientAsn.trim().toUpperCase();
  if (serverAddress) params.set("server_address", serverAddress);
  if (clientAsn) params.set("client_asn", clientAsn);
  if (filters.networkTransport) params.set("network_transport", filters.networkTransport);
  if (filters.failureStage) params.set("failure_stage", filters.failureStage);
  return params;
}

export function buildVpnBlockSummaryParams(
  hours: VpnBlockWindowHours,
  limit = 50
): URLSearchParams {
  return new URLSearchParams({
    hours,
    limit: String(limit),
  });
}

export function formatServerEndpoint(address: string, port?: number | null): string {
  const clean = address.trim();
  if (!clean) return "—";
  return port ? `${clean}:${port}` : clean;
}

export function formatOperatorPrimary(operatorName: string, mccMnc: string): string {
  const name = operatorName.trim();
  const code = mccMnc.trim();
  if (name && code) return `${name} (${code})`;
  return name || code || "—";
}

export function formatGeoLocation(country: string, region: string, city?: string): string {
  const parts = [country.trim(), region.trim(), (city || "").trim()].filter(Boolean);
  return parts.length ? parts.join(" · ") : "—";
}

export function failureStageBadgeVariant(stage: string): "danger" | "warning" | "muted" {
  if (stage === "xray_outbound_errors" || stage === "tunnel_start") return "danger";
  if (stage === "post_connect_probe" || stage === "network_change") return "warning";
  return "muted";
}
