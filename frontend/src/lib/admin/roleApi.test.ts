import { describe, expect, it, vi } from "vitest";
import ru from "../../../../locales/ru.json";
import en from "../../../../locales/en.json";

import { createRoleApi, roleErrorMessage } from "./roleApi";
import type { AdminApi } from "./stores/usersStoreState";

const messages: Record<string, string> = {
  error_role_account_not_found: "Account not found. Pick a user from the search results.",
  error_role_revoke_failed: "Could not revoke access.",
  roles_update_failed: "Could not change access. Try again.",
};

function at(key: string, vars: Record<string, unknown> = {}, fallback = ""): string {
  if (key === "error_with_details") return `${vars.message} (${vars.details})`;
  return messages[key] || fallback || key;
}

function rejectedGrant(reply: Record<string, unknown>): Promise<unknown> {
  const api = vi.fn(async () => reply) as unknown as AdminApi;
  return createRoleApi(api)
    .grant("ab12cd", "admin")
    .then(
      () => null,
      (error: unknown) => error
    );
}

describe("role change errors", () => {
  it("translates a rejected grant instead of showing the code", async () => {
    const error = await rejectedGrant({
      ok: false,
      error: "account_not_found",
      message: "account_not_found",
    });
    expect(roleErrorMessage(error, at)).toBe(messages.error_role_account_not_found);
  });

  it("keeps the server explanation next to the translated reason", async () => {
    const error = await rejectedGrant({
      ok: false,
      error: "role_revoke_failed",
      message: "Cannot revoke the last owner",
    });
    expect(roleErrorMessage(error, at)).toBe(
      `${messages.error_role_revoke_failed} (Cannot revoke the last owner)`
    );
  });

  it("falls back to a readable message for unknown codes and network failures", async () => {
    const unknown = await rejectedGrant({ ok: false, error: "role_storage_locked" });
    expect(roleErrorMessage(unknown, at)).toBe(messages.roles_update_failed);
    const empty = await rejectedGrant({});
    expect(roleErrorMessage(empty, at)).toBe(messages.roles_update_failed);
    expect(roleErrorMessage(new TypeError("Failed to fetch"), at)).toBe(
      messages.roles_update_failed
    );
  });

  it("has both base translations for every role error", () => {
    const codes = [
      "account_identifier_required",
      "account_not_found",
      "invalid_role_request",
      "owner_role_required",
      "role_revoke_failed",
    ];
    for (const [locale, bundle] of Object.entries({ ru, en }) as [
      string,
      Record<string, string>,
    ][]) {
      const translate = (key: string) => bundle[`admin_${key}`] || "";
      expect(roleErrorMessage(new TypeError("offline"), translate), locale).toBeTruthy();
      for (const code of codes) {
        const message = roleErrorMessage(
          Object.assign(new Error(code), { payload: { ok: false, error: code } }),
          translate
        );
        expect(message, `${locale}:${code}`).toBeTruthy();
        expect(message, `${locale}:${code}`).not.toBe(bundle.admin_roles_update_failed);
      }
    }
  });
});
