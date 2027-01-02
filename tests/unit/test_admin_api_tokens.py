import unittest
from datetime import UTC, datetime, timedelta

from bot.services.admin_api_tokens import (
    TOKEN_PREFIX,
    InvalidScopesError,
    access_for_method,
    area_for_path,
    bearer_admin_api_token,
    expiry_from_days,
    hash_token,
    hashes_match,
    is_active,
    issue_token,
    looks_like_admin_api_token,
    normalize_name,
    normalize_scopes,
    scope_allows,
    should_touch_last_used,
)

KNOWN_AREAS = {"users", "payments", "settings", "backup-archives", "plugins", "minishop-blacklist"}


class AdminApiTokenSecretTests(unittest.TestCase):
    def test_existing_token_index_is_unchanged(self):
        stored = "7c430738c33b8c37adf1ff261dbb0c97ae65315147af6ed15a891b92957a5dcb"
        self.assertTrue(hashes_match(TOKEN_PREFIX + "A" * 43, stored))
        self.assertFalse(hashes_match(TOKEN_PREFIX + "A" * 42 + "B", stored))
        self.assertFalse(looks_like_admin_api_token(TOKEN_PREFIX + "A" * 42 + "="))
        self.assertFalse(looks_like_admin_api_token(TOKEN_PREFIX + "/" * 42 + "8"))

    def test_only_api_tokens_can_be_indexed(self):
        with self.assertRaisesRegex(ValueError, "invalid_api_token"):
            hash_token("not an API token")
        self.assertFalse(hashes_match("not an API token", issue_token().token_hash))

    def test_issued_token_is_prefixed_random_and_stored_only_as_digest(self):
        first = issue_token()
        second = issue_token()

        self.assertTrue(first.secret.startswith(TOKEN_PREFIX))
        self.assertEqual(len(first.secret), len(TOKEN_PREFIX) + 43)
        self.assertNotEqual(first.secret, second.secret)
        self.assertEqual(first.token_hash, hash_token(first.secret))
        self.assertNotIn(first.secret, first.token_hash)
        self.assertEqual(first.hint, first.secret[-4:])
        self.assertTrue(looks_like_admin_api_token(first.secret))
        self.assertTrue(hashes_match(first.secret, first.token_hash))
        self.assertFalse(hashes_match(second.secret, first.token_hash))

    def test_token_shape_is_checked_before_any_lookup(self):
        for size in (32, 42, 44, 128):
            self.assertFalse(looks_like_admin_api_token(TOKEN_PREFIX + "A" * size))
        self.assertFalse(looks_like_admin_api_token("msk_short"))
        self.assertFalse(looks_like_admin_api_token("abc_" + "x" * 43))
        self.assertFalse(looks_like_admin_api_token(TOKEN_PREFIX + "bad chars !" * 4))

    def test_bearer_header_only_selects_api_tokens(self):
        self.assertEqual(bearer_admin_api_token("Bearer msk_abc"), "msk_abc")
        self.assertEqual(bearer_admin_api_token("bearer   msk_abc "), "msk_abc")
        self.assertIsNone(bearer_admin_api_token("Bearer eyJsession.token"))
        self.assertIsNone(bearer_admin_api_token("Basic msk_abc"))
        self.assertIsNone(bearer_admin_api_token(""))


class AdminApiScopeTests(unittest.TestCase):
    def test_area_and_access_come_from_the_admin_path_and_method(self):
        self.assertEqual(area_for_path("/api/admin/users/42/extend"), "users")
        self.assertEqual(area_for_path("/api/admin/minishop-blacklist"), "minishop-blacklist")
        self.assertIsNone(area_for_path("/api/me"))
        self.assertIsNone(area_for_path("/api/admin/"))
        self.assertEqual(access_for_method("GET"), "read")
        self.assertEqual(access_for_method("head"), "read")
        self.assertEqual(access_for_method("POST"), "write")
        self.assertEqual(access_for_method("DELETE"), "write")

    def test_write_implies_read_for_the_same_area_only(self):
        scopes = ("users:write",)
        self.assertTrue(scope_allows(scopes, "users", "read"))
        self.assertTrue(scope_allows(scopes, "users", "write"))
        self.assertFalse(scope_allows(scopes, "payments", "read"))

    def test_read_wildcard_never_reaches_writes_or_high_risk_reads(self):
        scopes = ("*:read",)
        self.assertTrue(scope_allows(scopes, "users", "read"))
        self.assertTrue(scope_allows(scopes, "settings", "read"))
        self.assertFalse(scope_allows(scopes, "users", "write"))
        self.assertFalse(scope_allows(scopes, "backup-archives", "read"))

    def test_full_wildcard_skips_high_risk_permissions(self):
        scopes = ("*",)
        self.assertTrue(scope_allows(scopes, "users", "write"))
        self.assertTrue(scope_allows(scopes, "plugins", "read"))
        self.assertTrue(scope_allows(scopes, "checkout-layouts", "read"))
        self.assertTrue(scope_allows(scopes, "partner-withdrawals", "read"))
        for area in (
            "appearance",
            "checkout-layouts",
            "partner-withdrawals",
            "plugins",
            "settings",
        ):
            self.assertFalse(scope_allows(scopes, area, "write"), area)
        self.assertFalse(scope_allows(scopes, "backup-archives", "read"))

    def test_high_risk_permission_needs_its_own_scope(self):
        self.assertTrue(scope_allows(("*", "settings:write"), "settings", "write"))
        self.assertTrue(scope_allows(("backup-archives:read",), "backup-archives", "read"))
        for area in ("appearance", "checkout-layouts", "partner-withdrawals"):
            self.assertTrue(scope_allows(("*", f"{area}:write"), area, "write"), area)
            self.assertEqual(
                normalize_scopes(["*", f"{area}:write"], KNOWN_AREAS | {area}),
                ("*", f"{area}:write"),
            )

    def test_token_and_role_management_are_never_reachable(self):
        for area in ("api-tokens", "roles", "mcp"):
            self.assertFalse(scope_allows(("*", f"{area}:write"), area, "read"))
            self.assertFalse(scope_allows(("*", f"{area}:write"), area, "write"))

    def test_normalize_scopes_sorts_dedupes_and_drops_what_wildcards_cover(self):
        self.assertEqual(
            normalize_scopes(["users:read", "*", "USERS:write", "settings:write"], KNOWN_AREAS),
            ("*", "settings:write"),
        )
        self.assertEqual(
            normalize_scopes(["*:read", "users:read", "payments:write"], KNOWN_AREAS),
            ("*:read", "payments:write"),
        )
        self.assertEqual(
            normalize_scopes(["*:read", "backup-archives:read"], KNOWN_AREAS),
            ("*:read", "backup-archives:read"),
        )
        self.assertEqual(
            normalize_scopes(["minishop-blacklist:read"], KNOWN_AREAS),
            ("minishop-blacklist:read",),
        )

    def test_normalize_scopes_rejects_malformed_unknown_and_forbidden_scopes(self):
        cases = {
            "users": "invalid_scope",
            "users:admin": "invalid_scope",
            "roles:write": "scope_not_grantable",
            "api-tokens:read": "scope_not_grantable",
            "ghost:read": "unknown_scope_area",
        }
        for scope, code in cases.items():
            with self.subTest(scope=scope), self.assertRaises(InvalidScopesError) as ctx:
                normalize_scopes([scope], KNOWN_AREAS)
            self.assertEqual(ctx.exception.code, code)
        with self.assertRaises(InvalidScopesError) as ctx:
            normalize_scopes([], KNOWN_AREAS)
        self.assertEqual(ctx.exception.code, "scopes_required")


class AdminApiTokenLifecycleTests(unittest.TestCase):
    def test_name_is_trimmed_and_bounded(self):
        self.assertEqual(normalize_name("  Claude   Code  "), "Claude Code")
        with self.assertRaises(ValueError):
            normalize_name("   ")
        with self.assertRaises(ValueError):
            normalize_name("x" * 65)

    def test_expiry_and_activity(self):
        now = datetime(2026, 12, 13, tzinfo=UTC)
        self.assertIsNone(expiry_from_days(None, now=now))
        self.assertEqual(expiry_from_days(30, now=now), now + timedelta(days=30))
        for days in (0, 3651):
            with self.subTest(days=days), self.assertRaises(ValueError):
                expiry_from_days(days, now=now)

        self.assertTrue(is_active(revoked_at=None, expires_at=None, now=now))
        self.assertTrue(is_active(revoked_at=None, expires_at=now + timedelta(seconds=1), now=now))
        self.assertFalse(is_active(revoked_at=None, expires_at=now, now=now))
        self.assertFalse(is_active(revoked_at=now, expires_at=None, now=now))

    def test_last_used_is_touched_at_most_once_a_minute(self):
        now = datetime(2026, 12, 13, tzinfo=UTC)
        self.assertTrue(should_touch_last_used(None, now=now))
        self.assertFalse(should_touch_last_used(now - timedelta(seconds=30), now=now))
        self.assertTrue(should_touch_last_used(now - timedelta(minutes=1), now=now))


if __name__ == "__main__":
    unittest.main()
