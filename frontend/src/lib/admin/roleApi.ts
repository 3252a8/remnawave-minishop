import { builtApiPath } from "../webapp/publicApi";
import { adminErrorMessage } from "./errors";
import type { AdminApi } from "./stores/usersStoreState";

export type Role = "owner" | "admin";
export type RoleAssignment = {
  user_id: number;
  email: string | null;
  minishop_id: string | null;
  role: Role;
};
export type RoleCandidate = {
  minishop_id: string;
  email: string | null;
  username: string | null;
  first_name: string | null;
};
export type RoleApi = {
  list: () => Promise<RoleAssignment[] | null>;
  candidates: (query: string) => Promise<RoleCandidate[]>;
  grant: (minishopId: string, role: Role) => Promise<void>;
  revoke: (userId: number, role: Role) => Promise<void>;
};

type Translate = (key: string, params?: Record<string, unknown>, fallback?: string) => string;

const RAW_ERROR_CODE = /^[a-z][a-z0-9]*(?:_[a-z0-9]+)+$/;

function requireSuccess(response: { ok?: boolean; error?: string } | null | undefined): void {
  if (response?.ok) return;
  // Keep the envelope so `roleErrorMessage` can translate the code.
  throw Object.assign(new Error(response?.error || "role_update_failed"), {
    payload: response ?? {},
  });
}

/** A role change failure in the admin's language, never a bare code or "Failed to fetch". */
export function roleErrorMessage(error: unknown, at: Translate): string {
  const fallback = at("roles_update_failed", {}, "Could not change access. Try again.");
  if (error instanceof TypeError) return fallback;
  const message = adminErrorMessage(error, at, fallback);
  return !message || RAW_ERROR_CODE.test(message) ? fallback : message;
}

export function createRoleApi(api: AdminApi): RoleApi {
  return {
    async list() {
      const response = await api("/admin/roles");
      return response?.ok && "roles" in response ? (response.roles as RoleAssignment[]) : null;
    },
    async candidates(query) {
      const path = builtApiPath<"/api/admin/roles/candidates">(
        `/admin/roles/candidates?q=${encodeURIComponent(query.trim())}`
      );
      const response = await api(path);
      if (!response?.ok || !("users" in response)) return [];
      return response.users as RoleCandidate[];
    },
    async grant(minishopId, role) {
      requireSuccess(
        await api("/admin/roles", {
          method: "POST",
          body: JSON.stringify({ minishop_id: minishopId, role }),
        })
      );
    },
    async revoke(userId, role) {
      const path = builtApiPath<"/api/admin/roles/{user_id}/{role}">(
        `/admin/roles/${encodeURIComponent(String(userId))}/${role}`
      );
      requireSuccess(await api(path, { method: "DELETE" }));
    },
  };
}
