# App Push phase 2: completion summary

Date: 2026-12-01. Status: **Phase 2 backend implementation and automated verification completed** on branch `wip/notifications-phase2-checkpoint`.

## Follow-up fixes completed after checkpoint

1. Fixed the device route test fixture in `tests/unit/test_app_push_plugin.py` (`trusted_proxies` and real webapp rate-limit buckets/lock) and switched the unit test SQLite DB from `:memory:` (`StaticPool`) to a per-test temporary file so concurrent worker tasks use independent connections without transaction clobbering.
2. Decomposed account-linking, security-push, and account-merge reactions out of `backend/bot/services/event_reactions.py` into `backend/bot/services/event_reactions_account.py` (`AccountEventReactionsMixin`) to satisfy the 1,000-line module-size gate, and updated `tests/unit/test_event_reactions.py` monkeypatch targets accordingly.
3. Fixed cross-account metadata isolation in `AppPushStore.upsert_device()`: account reassignment now unconditionally overwrites `hwid_token`, `device_label`, `app_version`, `app_flavor`, and `locale` instead of retaining the previous user's values.
4. Fixed `FcmHttpV1Sender` error classification: transient OAuth2 HTTP `429`/`5xx` responses now return `RETRY`, and HTTP `403` `SENDER_ID_MISMATCH` now returns `GONE` (`token_sender_mismatch`) immediately without a redundant OAuth refresh.
5. Aligned `GET /api/me` (`WEBAPP_USER_SCHEMA` + `UserNotificationPreferences.as_dict()`) and frontend `NotificationPreferences` (`marketing_push`, `system_push`, `push_notifications_enabled`) so Web App preference updates preserve split mobile push toggles; made `AdminBroadcastBody.mobile_push_platform` optional on the wire (`default_factory=lambda: "all"`).
6. Switched four settings reads to direct `settings.<ATTR>` access to satisfy `test_settings_access_hygiene.py`, and updated `test_migration_chain_snapshot.py` (`0117`, `0118`) and `test_plugins_loader.py` (`app_push`).
7. Added PostgreSQL + Redis integration tests in `tests/integration/test_app_push_postgres.py` covering core/plugin migrations (`0117`, `0118`, `app_push.0001_initial`), concurrent `FOR UPDATE SKIP LOCKED` claims, advisory-lock serialization on reassign/unregister during in-flight sends, and multi-provider Redis deduplication (`web:` vs `app:`).
8. Regenerated OpenAPI (`docs/openapi.json`, `docs-site/public/openapi.json`), TypeScript API types (`frontend/src/lib/api/openapi.generated.ts`), and settings manifest (`frontend/src/lib/webapp/settingsManifest.generated.json`).

Note: live FCM delivery to a physical Android device remains part of Phase 3 (Android client) / staging deployment.

---

## Original checkpoint notes (historical)

## Repositories and branches

- Backend: `/home/normis/Projects/remnawave-minishop`, branch
  `wip/notifications-phase2-checkpoint`, based on `7a088875` (`main` at task start).
  The backend working tree was clean before this task.
- Android: `/home/normis/Projects/Android/freemanvpn-android`, same checkpoint branch,
  based on `9c81d58` (phase 1 already implemented). The Android repository contains
  the [original plan](https://github.com/losogudok/freemanvpn-android/blob/wip/notifications-phase2-checkpoint/docs/notifications-plan.md)
  and a short handoff at `docs/task-results/notifications-phase2-handoff.md`.
- Checkpoint branches keep the unfinished changes out of `main`; backend pushes to
  `main` trigger `.github/workflows/production.yml`.
- At task start Android already had an unrelated AGP `9.5.1` → `9.5.3` edit in
  `gradle/libs.versions.toml` and untracked `.agents/` and `.codex/` directories.
  Those local changes are preserved and excluded from checkpoint commits. Its five
  existing commits ahead of `origin/main` are ancestors of the Android checkpoint.

## Implemented in source

These are implemented areas, not a declaration that all acceptance checks passed.

1. **Multiple PUSH providers** (`backend/bot/services/notification_channels.py`):
   Web Push and App Push share `NotificationChannel.PUSH`, using `web:` and `app:`
   destination namespaces. Existing fanout entry points remain available; Web Push
   provider/worker/broadcast code was adjusted for coexistence.
2. **Split push preferences**: user fields, preference serialization and patch
   schemas, policy and DAL updates for `system_push` / `marketing_push`, retaining
   legacy `push` / `push_notifications_enabled` behavior. Support, direct admin
   and security categories bypass ordinary opt-out policy.
3. **Built-in `app_push` plugin** (`backend/bot/plugins/builtin/app_push/`):
   - `__init__.py`: loader registration, web routes, providers and worker task.
   - `store.py`, `locking.py`: encrypted device-token storage, registration,
     reassignment/revocation, pending-delivery cancellation and durable queue.
   - `sender_fcm.py`: RS256 service-account JWT, cached OAuth access token,
     data-only FCM HTTP v1 requests, bounded responses, no redirects and response
     classification including expired/unregistered tokens and transient failures.
   - `worker.py`: delivery leases, retry/backoff, token revocation and terminal
     delivery state handling.
   - `payload.py`: versioned payload, category priorities, route validation,
     sanitization and credential checks.
   - `routes.py`: authenticated, rate-limited status/register/unregister endpoints
     under `/api/push/devices/`, with request/response contracts.
   - `broadcast.py`, `callbacks.py`: `mobile_push` broadcast provider and durable
     completion callbacks, including platform targeting.
4. **Models and migrations**:
   - `backend/db/app_push_models.py`: `ext_app_push_devices` and
     `ext_app_push_deliveries`.
   - Plugin migration `app_push.0001_initial` in `app_push/migrations.py`.
   - Core migrations `0117_split_push_notification_preferences` and
     `0118_broadcast_mobile_push_platform`, registered in `chains.py`.
5. **Broadcast/API integration**: `mobile_push_platform` model/DAL/admin API field,
   channel availability and resolution, broadcast delivery service integration.
   No hand-written frontend UI changes were made for a platform-filter selector.
6. **Telegram parity gaps**: push fanout additions for direct admin messages
   (HTTP and bot handlers), partner updates, external-auth/security events,
   account linking/merge and subscription-link reissue. Key locations are
   `users_communication.py`, `users_actions.py`, `user_management_state.py`,
   `event_reactions.py`, `event_reactions_external_auth.py`,
   `notification_partner.py`, and `webapp/subscription_reissue.py`.
7. **Configuration and contracts**: `backend/config/settings_app_push.py`, settings
   mixin/manifest wiring, RU/EN locale entries, OpenAPI in both docs locations,
   generated frontend API types and demo settings manifest.
8. **Tests**: new `tests/contracts/test_app_push_contract.py` and
   `tests/unit/test_app_push_plugin.py`; existing channel and preference tests
   updated. Tests exercise SQLite-backed storage/queues and mocked FCM HTTP,
   including coexistence, reassignment, delivery locks, revocation/retries,
   payload redaction, platform targeting and callbacks.

## Verification at checkpoint

Rechecked on 2026-12-01 after the stop request:

- `git diff --check`: passed.
- `python -m ruff check .`: passed.
- `python -m ruff format --check .`: passed, 1,662 files already formatted.
- `npm run typecheck:py` with the cached Python environment: passed,
  no issues in 1,537 source files (informational untyped-body notes remain).
- The targeted test command below: **292 passed, 1 failed, 2 subtests passed**
  in 27.26 seconds. This reproduces the previous interrupted run's same failure.
- `python scripts/check_architecture.py`: **failed**:
  `backend/bot/services/event_reactions.py: 1082 lines, max is 1000`.

The known failing test is:

```text
tests/unit/test_app_push_plugin.py::AppPushPluginTests::test_device_routes_status_register_and_unregister
tests/unit/test_app_push_plugin.py:773: expected status 200, got 500
AttributeError: 'types.SimpleNamespace' object has no attribute 'trusted_proxies'
```

`app_push/routes.py:_rate_limited()` calls the shared `client_ip(request)` helper,
which reads `settings.trusted_proxies`. The `_make_settings()` fixture in the test
does not provide this property. Start by completing the fixture to match the real
settings contract (compare the Web Push route tests). Do not weaken production
proxy handling to accommodate an incomplete fixture. The rest of that route test
has not run past its first assertion.

`npm run check` was also run with the cached Python environment. Both lockfiles,
dev-mock seed drift and all documentation checks passed; the command then stopped
at the same architecture failure. Full pytest and frontend checks were not reached.
There is no complete green test matrix, real FCM/device delivery evidence,
PostgreSQL/Redis acceptance run, deployment or CI acceptance for this checkpoint.

## Resume order

1. Read `AGENTS.md` and `CONTRIBUTING.md` here, then phase 2 of the Android plan.
   Inspect both working trees before editing; preserve unrelated Android changes.
2. Fix the test fixture above and rerun the device route test, then the targeted
   notification tests. Investigate any further failures that become reachable.
3. Decompose the added reactions in `event_reactions.py` into suitable service
   modules to pass the architecture gate; do not just raise the module-size cap.
4. Review the implementation against the plan, especially account isolation,
   registration/send locking, worker leases, multi-provider deduplication,
   payload safety, notification-policy parity and broadcast callbacks.
5. Add/run realistic PostgreSQL/Redis integration coverage for migrations,
   concurrent claims, reassign/unregister while sending, callback recovery and
   mixed Web/App Push delivery. Current new DB tests use SQLite and fake HTTP;
   they are not evidence of production concurrency or external FCM behavior.
6. Regenerate artifacts after any contract/config change, then run all gates from
   `CONTRIBUTING.md` (`npm run check:local` prepares the cached local environment).
   Reconcile the original plan's checkboxes only after acceptance succeeds.
7. Configure and exercise FCM on an authorized test environment/device when ready.
   Android FCM registration/receiver/deep links are **phase 3** and not implemented
   by this task; APNs and Desktop inbox delivery are also future work.

## Commands

The existing environment used for the results above is:

```sh
cd /home/normis/Projects/remnawave-minishop
export PATH="/home/normis/.cache/minishop/test-envs/core/f44328b4adf78e0966bfb388d2cab989b7bc20f0d7bcb036b153bdcb5b8ea3f9/bin:$PATH"
python -m pytest -q tests/unit/test_app_push_plugin.py::AppPushPluginTests::test_device_routes_status_register_and_unregister
```

Targeted regression command (the checkpoint result above uses this exact set):

```sh
python -m pytest -q \
  tests/contracts/test_app_push_contract.py tests/unit/test_app_push_plugin.py \
  tests/contracts/test_web_push_contract.py tests/contracts/test_notification_channel_contract.py \
  tests/contracts/test_broadcast_channel_contract.py tests/contracts/test_openapi_artifact.py \
  tests/contracts/test_settings_manifest_demo_sync.py tests/contracts/test_admin_settings_manifest_i18n.py \
  tests/contracts/test_admin_locale_keys.py tests/unit/test_notification_channels.py \
  tests/unit/test_notification_channel_wiring.py tests/unit/test_notification_channel_reliability.py \
  tests/unit/test_user_notification_policy.py tests/unit/test_user_notification_preferences.py \
  tests/unit/test_web_push_plugin.py tests/unit/test_web_push_broadcast.py \
  tests/unit/test_web_push_routes.py tests/unit/test_partner_notifications.py tests/unit/test_broadcast_channels.py
```

Artifact generation, when needed (do not hand-edit generated files):

```sh
PYTHONPATH=backend python -m bot.app.web.openapi
npm --prefix docs-site run sync:docs
npm --prefix frontend run generate:api-types
python scripts/export_settings_manifest.py
```

Apply the repository's formatter to generated frontend JSON if required and run
the corresponding drift tests. The checkpoint's targeted OpenAPI, manifest and
locale tests passed; the generated TypeScript was not independently regenerated
again during the stop/save turn.

## Runtime configuration boundary

`APP_PUSH_ENABLED` defaults to `False`. New settings also include `FCM_PROJECT_ID`,
`FCM_SERVICE_ACCOUNT_JSON` (secret inline JSON or server file path),
`APP_PUSH_STORAGE_KEY` (secret), and `APP_PUSH_DELIVERY_TTL_SECONDS` (default 86400).
Use a stable explicit storage key for deployed token encryption. Only FCM is
implemented; platform-neutral rows and filters do not imply APNs/inbox support.
No credentials were configured and no deployment/migration on a running service
was performed by this task or by the checkpoint save turn.
