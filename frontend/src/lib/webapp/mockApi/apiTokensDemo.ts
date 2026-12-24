import type { components } from "$lib/api/openapi.generated";

type ApiToken = components["schemas"]["AdminApiTokenOut"];
type ApiArea = components["schemas"]["AdminApiAreaOut"];

const AREAS: ApiArea[] = [
  ["backup-archives", 2, 0, true, true],
  ["backups", 1, 3, false, true],
  ["broadcast", 2, 3, false, false],
  ["payments", 4, 1, false, false],
  ["plugins", 3, 9, false, true],
  ["promos", 3, 6, false, false],
  ["settings", 1, 1, false, true],
  ["stats", 2, 0, false, false],
  ["support", 4, 3, false, false],
  ["themes", 9, 7, false, true],
  ["users", 20, 17, false, false],
].map(([area, reads, writes, highRead, highWrite]) => ({
  area: String(area),
  read_operations: Number(reads),
  write_operations: Number(writes),
  high_risk_read: Boolean(highRead),
  high_risk_write: Boolean(highWrite),
}));

let tokens: ApiToken[] = [
  {
    token_id: 2,
    name: "Claude Code",
    token_hint: "Qx7a",
    scopes: ["*:read", "users:write"],
    status: "active",
    owner_user_id: 1,
    owner_label: "owner@example.com",
    is_own: true,
    created_at: "2026-12-01T09:12:00+00:00",
    expires_at: "2027-03-01T09:12:00+00:00",
    last_used_at: "2026-12-12T18:40:00+00:00",
    last_used_ip: "203.0.113.7",
    revoked_at: null,
  },
  {
    token_id: 1,
    name: "Weekly report",
    token_hint: "m2Lp",
    scopes: ["stats:read", "payments:read"],
    status: "revoked",
    owner_user_id: 1,
    owner_label: "owner@example.com",
    is_own: true,
    created_at: "2026-11-02T07:00:00+00:00",
    expires_at: null,
    last_used_at: "2026-11-30T07:00:00+00:00",
    last_used_ip: "203.0.113.7",
    revoked_at: "2026-12-01T09:00:00+00:00",
  },
];
let nextId = 3;

/** In-memory admin API tokens for the docs demo; undefined for other routes. */
export function apiTokensResponse(path: string, options: RequestInit): unknown {
  if (!path.startsWith("/admin/api-tokens")) return undefined;
  const method = String(options.method || "GET").toUpperCase();
  if (method === "GET") {
    return {
      ok: true,
      tokens,
      areas: AREAS,
      mcp_path: "/api/admin/mcp",
      token_prefix: "msk_",
      is_owner: true,
    };
  }
  const revoke = /^\/admin\/api-tokens\/(\d+)\/revoke$/.exec(path);
  if (revoke) {
    const tokenId = Number(revoke[1]);
    tokens = tokens.map((token) =>
      token.token_id === tokenId
        ? { ...token, status: "revoked", revoked_at: new Date().toISOString() }
        : token
    );
    const token = tokens.find((item) => item.token_id === tokenId);
    return token ? { ok: true, token } : { ok: false, error: "api_token_not_found" };
  }
  const draft = JSON.parse(
    String(options.body || "{}")
  ) as components["schemas"]["AdminApiTokenCreateBody"];
  const now = new Date();
  const days = draft.expires_in_days ?? null;
  const token: ApiToken = {
    token_id: nextId++,
    name: draft.name,
    token_hint: "dEm0",
    scopes: draft.scopes,
    status: "active",
    owner_user_id: 1,
    owner_label: "owner@example.com",
    is_own: true,
    created_at: now.toISOString(),
    expires_at: days === null ? null : new Date(now.getTime() + days * 86_400_000).toISOString(),
    last_used_at: null,
    last_used_ip: null,
    revoked_at: null,
  };
  tokens = [token, ...tokens];
  return { ok: true, token, secret: "msk_demo-token-shown-once-in-the-real-panel-dEm0" };
}
