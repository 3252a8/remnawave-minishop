export function adminDiagnosticsDemoResponse(cleanPath: string, params: URLSearchParams): unknown {
  if (cleanPath === "/admin/diagnostics/vpn-blocks/summary") {
    const hours = Number(params.get("hours") || 24);
    return {
      ok: true,
      window_hours: hours,
      total_reports: 0,
      unique_users: 0,
      by_server: [],
      by_operator: [],
      by_server_operator: [],
    };
  }

  if (cleanPath === "/admin/diagnostics/vpn-blocks") {
    const hours = Number(params.get("hours") || 24);
    const limit = Number(params.get("limit") || 50);
    const offset = Number(params.get("offset") || 0);
    return {
      ok: true,
      window_hours: hours,
      total: 0,
      limit,
      offset,
      reports: [],
    };
  }

  return undefined;
}
