export type AdminVpnBlocksPath =
  "/admin/diagnostics/vpn-blocks" | `/admin/diagnostics/vpn-blocks?${string}`;

export function buildAdminVpnBlocksPath(params?: URLSearchParams): AdminVpnBlocksPath {
  const query = params?.toString();
  return (
    query ? `/admin/diagnostics/vpn-blocks?${query}` : "/admin/diagnostics/vpn-blocks"
  ) as AdminVpnBlocksPath;
}

export type AdminVpnBlocksSummaryPath =
  "/admin/diagnostics/vpn-blocks/summary" | `/admin/diagnostics/vpn-blocks/summary?${string}`;

export function buildAdminVpnBlocksSummaryPath(
  params?: URLSearchParams
): AdminVpnBlocksSummaryPath {
  const query = params?.toString();
  return (
    query
      ? `/admin/diagnostics/vpn-blocks/summary?${query}`
      : "/admin/diagnostics/vpn-blocks/summary"
  ) as AdminVpnBlocksSummaryPath;
}
