const WEBAPP_API_BASE = "/api";

export function buildApiUrl(path: string): string {
  const value = String(path || "").trim();
  if (!value) return WEBAPP_API_BASE;
  if (value.startsWith("/api")) return value;
  return `${WEBAPP_API_BASE}/${value.replace(/^\/+/, "")}`;
}
