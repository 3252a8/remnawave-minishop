import asyncio
import importlib.util
import json
from datetime import UTC, datetime
from pathlib import Path
from threading import Event
from unittest.mock import AsyncMock, MagicMock

import pytest

from bot.middlewares.i18n import JsonI18n
from bot.services import (
    core_update_changes,
    core_update_notices,
    core_update_publications,
    core_updates,
)


def test_update_changes_compare_exact_builds_and_link_the_merged_branch(monkeypatch):
    base, topic, tip, target = (letter * 40 for letter in "abcd")
    session = MagicMock()
    response = session.get.return_value.__aenter__.return_value
    response.json = AsyncMock(
        return_value={
            "base_commit": {"sha": base},
            "status": "ahead",
            "total_commits": 3,
            "commits": [
                {"sha": topic, "commit": {"message": "fix: work"}, "parents": [{"sha": base}]},
                {"sha": tip, "commit": {"message": "test: work"}, "parents": [{"sha": topic}]},
                {
                    "sha": target,
                    "commit": {"message": "fix: finish (#158)"},
                    "parents": [{"sha": base}, {"sha": tip}],
                },
            ],
        }
    )
    client = MagicMock()
    client.return_value.__aenter__.return_value = session
    monkeypatch.setattr(core_update_changes.aiohttp, "ClientSession", client)
    snapshot = AsyncMock(
        side_effect=[
            "## dev\n### Добавлено\n- Уже есть.\n",
            "## dev\n### При обновлении\n- Миграция\n  данных.\n"
            f"### Исправлено\n- Оплата. [sha](https://gitlab.com/3252a8/remnawave-minishop/-/commit/{topic})\n"
            f"## v1.0.0\n### Добавлено\n- Уже есть. [sha](https://github.com/3252a8/remnawave-minishop/commit/{base})\n",
        ]
    )
    monkeypatch.setattr(core_update_changes, "_snapshot", snapshot)
    changes = asyncio.run(core_update_changes._read_changes(base[:8], target))
    assert [call.args[1] for call in snapshot.await_args_list] == [base, target]
    assert changes.entries is not None
    assert [(entry.category, entry.text, entry.pulls) for entry in changes.entries] == [
        ("upgrade", "Миграция данных.", []),
        ("fixed", "Оплата.", [158]),
    ]
    assert [commit.revision for commit in changes.commits] == [target, tip, topic]
    assert not asyncio.run(core_update_changes.update_changes("dev", target))

    # A large generated file may cause GitHub's compare endpoint to time out.
    history = response.json.return_value["commits"]
    response.json.side_effect = [
        TimeoutError(),
        {"id": base},
        [
            {
                "id": c["sha"],
                "message": c["commit"]["message"],
                "parent_ids": [p["sha"] for p in c["parents"]],
            }
            for c in reversed(history)
        ],
    ]
    snapshot.side_effect = None
    snapshot.return_value = "## dev\n"
    fallback = asyncio.run(core_update_changes._read_changes(base[:8], target))
    assert fallback.commits == changes.commits
    assert fallback.total == 3
    assert session.get.call_args.kwargs["params"]["ref_name"] == f"{base}..{target}"


def test_update_changes_announce_only_what_the_range_wrote():
    merged, fix, feature = (letter * 40 for letter in "abc")

    def commit(sha: str) -> str:
        return f"[{sha[:8]}](https://gitlab.com/3252a8/remnawave-minishop/-/commit/{sha})"

    compare = (
        "[Сравнить с v1.0.0](https://gitlab.com/3252a8/remnawave-minishop/-/compare/v1.0.0...dev)."
    )
    before = (
        "# Список изменений\n\n## dev\n\n### Добавлено\n\n"
        f"- Можно выбрать шаблон.\n  Редактор сохраняет копию.\n  {commit(merged)}\n\n"
        "- Подсказка у кнопки. Она закрывается крестиком. Её можно открыть снова.\n\n"
        f"### При обновлении\n\n- Миграция 0157 создаёт таблицы.\n\n{compare}\n\n"
        "## v1.0.0\n\n### Добавлено\n\n- Старое.\n"
    )
    after = (
        "# Список изменений\n\n## dev\n\n### Добавлено\n\n"
        f"- Токены для интеграций.\n  {commit(feature)}\n\n"
        "- Можно выбрать шаблон.\n  Рисунок «Афиши» затухает плавно.\n"
        f"  Редактор сохраняет копию.\n  {commit(merged)} {commit(fix)}\n\n"
        "- Подсказка у кнопки.\n\n"
        "### При обновлении\n\n- Миграция 0157 создаёт таблицы.\n\n"
        f"- Миграция 0159 создаёт таблицу токенов.\n\n{compare}\n\n"
        "## v1.0.0\n\n### Добавлено\n\n- Старое.\n"
    )
    commits = [
        core_update_changes.UpdateCommit(revision=sha, title="", pull=pull)
        for sha, pull in ((feature, None), (fix, 168))
    ]

    entries = core_update_changes.compare_entries(
        before, after.replace("\n", "\r\n"), commits, complete=True
    )

    # A bullet that stops being the last of its section is not new, the compare
    # link below a list belongs to no bullet, an extended bullet shows only the
    # extension and a shortened one shows nothing.
    assert [(e.category, e.text, e.revisions, e.pulls) for e in entries] == [
        ("added", "Токены для интеграций.", [feature], []),
        ("added", "Рисунок «Афиши» затухает плавно.", [fix], [168]),
        ("upgrade", "Миграция 0159 создаёт таблицу токенов.", [], []),
    ]


def test_update_changes_locale_keys_match():
    keys = [
        {
            key
            for key, text in json.loads(
                Path(f"locales/{lang}.json").read_text(encoding="utf-8")
            ).items()
            if key.startswith("admin_core_update_changes") and text
        }
        for lang in ("ru", "en")
    ]
    assert "admin_core_update_changes" in keys[0]
    assert keys[0] == keys[1]


def test_running_core_build_identity_for_publication():
    revision = "a" * 40
    assert core_update_publications.build_publication(f"v3.8.6-dev+g{revision}") == (
        "dev",
        revision,
    )
    assert core_update_publications.build_publication(f"v3.8.6+g{revision}") == ("v3.8.6", revision)
    assert core_update_publications.build_publication("custom") == ("", "")


def test_stable_release_publication_requires_the_exact_revision(monkeypatch):
    revision = "a" * 40
    session = MagicMock()
    response = session.get.return_value.__aenter__.return_value
    response.json = AsyncMock(
        return_value={
            "tag_name": "v3.8.6",
            "commit": {"id": revision},
            "released_at": "2026-11-20T20:38:56.534Z",
        }
    )
    client = MagicMock()
    client.return_value.__aenter__.return_value = session
    monkeypatch.setattr(core_update_publications.aiohttp, "ClientSession", client)
    read = core_update_publications._read_publication
    assert asyncio.run(read("v3.8.6", revision)) == datetime(2026, 11, 20, 20, 38, 56, 534000, UTC)
    assert not asyncio.run(read("v3.8.6", "b" * 40))


def test_dev_uses_the_completed_promotion_step():
    revision = "a" * 40
    session = MagicMock()
    response = session.get.return_value.__aenter__.return_value
    response.json = AsyncMock(
        side_effect=[
            {
                "workflow_runs": [
                    {
                        "id": 1,
                        "head_sha": "b" * 40,
                        "head_branch": "dev",
                        "conclusion": "success",
                        "event": "push",
                        "created_at": "2026-11-23T07:00:00Z",
                    },
                    {
                        "id": 2,
                        "head_sha": revision,
                        "head_branch": "dev",
                        "conclusion": "success",
                        "event": "push",
                        "created_at": "2026-11-23T07:01:00Z",
                    },
                ]
            },
            {
                "jobs": [
                    {
                        "name": "Promote all verified dev images",
                        "conclusion": "success",
                        "steps": [
                            {
                                "name": "Verify revisions and update both registries",
                                "conclusion": "success",
                                "completed_at": "2026-11-23T07:32:32Z",
                            },
                        ],
                    },
                ]
            },
        ]
    )
    assert asyncio.run(core_update_publications._dev_promotion(session, revision)) == (
        "2026-11-23T07:32:32Z"
    )
    assert session.get.call_args.args[0].endswith("/actions/runs/2/jobs")


def host_executor():
    path = Path(__file__).resolve().parents[2] / "deploy/docker/core-updater.py"
    spec = importlib.util.spec_from_file_location("core_updater_host", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_image_check_compares_published_revision_and_caches_by_tag(monkeypatch):
    revision = "a" * 40
    remote = AsyncMock(
        return_value=core_updates.Release(tag="dev", revision=revision, version="dev")
    )
    monkeypatch.setattr(core_updates, "_published_image", remote)
    monkeypatch.setattr(core_updates, "_cache", {})
    monkeypatch.setattr(core_updates, "resolve_build_provenance", lambda: "official")
    monkeypatch.setattr(core_updates, "resolve_app_version", lambda: "v3.8.6-dev+g" + revision[:8])
    assert not core_updates.available(asyncio.run(core_updates.check_image("dev", "docker.io")))
    monkeypatch.setattr(core_updates, "resolve_app_version", lambda: "v3.8.6-dev+g12345678")
    assert core_updates.available(asyncio.run(core_updates.check_image("dev", "docker.io")))
    assert asyncio.run(core_updates.check_image("other/project:latest", "docker.io")) is None
    remote.assert_awaited_once_with("dev", "docker.io")
    remote.side_effect = TimeoutError()
    assert asyncio.run(core_updates.check_image("latest", "docker.io")) is None


@pytest.mark.parametrize("unready", ["missing", "different revision", None])
def test_publication_requires_all_three_images(monkeypatch, unready):
    revision = "a" * 40
    seen: set[str] = set()

    async def image_release(session, tag, registry, role):
        seen.add(role)
        if role == "frontend" and unready == "missing":
            raise ValueError("Image is missing")
        if role == "worker" and unready == "different revision":
            return core_updates.Release(tag=tag, revision="b" * 40, version="v3.9.0")
        return core_updates.Release(tag=tag, revision=revision, version="v3.9.0")

    monkeypatch.setattr(core_updates, "_image_release", image_release)
    monkeypatch.setattr(core_updates, "_cache", {})
    release = asyncio.run(core_updates.check_image("latest", "ghcr.io"))
    assert seen == {"backend", "worker", "frontend"}
    assert (release.revision if release else None) == (None if unready else revision)


@pytest.mark.parametrize(
    ("version", "channel"), [("dev-dev+gabcd1234", "dev"), ("v3.8.6+gabcd1234", "latest")]
)
def test_bundled_distribution_follows_base_core_channel(monkeypatch, version, channel):
    monkeypatch.setenv("MINISHOP_BUNDLED_PLUGIN_ARCHIVE", "/opt/minishop-plugin/package.zip")
    monkeypatch.setenv("IMAGE_TAG", "local-tag")
    monkeypatch.setattr(core_updates, "resolve_app_version", lambda: version)
    assert core_updates.image_tag() == channel


@pytest.mark.parametrize(
    ("language", "title", "new", "installed"),
    [
        ("ru", "Опубликовано обновление minishop:", "Новая версия", "Установлено"),
        ("en", "Minishop update published:", "New version", "Installed"),
    ],
)
def test_worker_notifies_linked_admins_once_and_obeys_preference(
    monkeypatch, language, title, new, installed
):
    ctx = MagicMock()
    ctx.settings.REDIS_KEY_PREFIX = "test"
    ctx.settings.DEFAULT_LANGUAGE = language
    ctx.bot.send_message = AsyncMock()
    ctx.notification_service.admin_telegram_ids = AsyncMock(return_value=[123, 456])
    locales = Path(__file__).resolve().parents[2] / "locales"
    ctx.require_i18n.return_value = JsonI18n(str(locales), default=language)
    values: dict[str, str] = {}

    async def write(key, value):
        values[key] = value

    redis = MagicMock()
    redis.get = AsyncMock(side_effect=values.get)
    redis.set = write
    monkeypatch.setattr(core_update_notices, "get_redis", AsyncMock(return_value=redis))
    monkeypatch.setattr(core_update_notices, "resolve_build_provenance", lambda: "official")
    monkeypatch.setattr(core_update_notices, "available", lambda release: True)
    current_revision = "12345678" + "a" * 32
    publication_times = {
        ("dev", current_revision): datetime(2026, 11, 21, 15, 0, tzinfo=UTC),
        ("v3.8.7", "a" * 40): datetime(2026, 11, 26, 22, 45, tzinfo=UTC),
        ("dev", "b" * 40): None,
    }
    lookup = AsyncMock(side_effect=lambda label, sha: publication_times[label, sha])
    monkeypatch.setattr(core_update_notices, "publication_time", lookup)
    monkeypatch.setattr(
        core_update_notices, "resolve_app_version", lambda: f"v3.8.6-dev+g{current_revision}"
    )
    monkeypatch.setattr(core_update_notices, "image_tag", lambda: "latest")
    release = core_updates.Release(tag="latest", revision="a" * 40, version="v3.8.7")
    monkeypatch.setattr(core_update_notices, "check_image", AsyncMock(return_value=release))
    lock = MagicMock()
    lock.__aenter__.return_value = True
    monkeypatch.setattr(core_update_notices, "redis_lock", lambda *args, **kwargs: lock)
    asyncio.run(core_update_notices.deliver_update_notices(ctx))
    asyncio.run(core_update_notices.deliver_update_notices(ctx))
    assert [call.args[0] for call in ctx.bot.send_message.await_args_list] == [123, 456]
    stable_notice = ctx.bot.send_message.await_args_list[0]
    assert stable_notice.kwargs["parse_mode"] == "HTML"
    assert stable_notice.kwargs["link_preview_options"].is_disabled
    assert lookup.await_count == 2
    commits = "https://gitlab.com/3252a8/remnawave-minishop/-/commit"
    current_line = (
        f'{installed} — <a href="{commits}/{current_revision}">v3.8.6-dev+g12345678</a>'
        ", 21.11.2026 18:00 UTC+3"
    )
    assert stable_notice.args[1] == (
        f"<b>{title}</b>\n\n"
        f'{new} — <a href="{commits}/{release.revision}">v3.8.7</a>, 27.11.2026 01:45 UTC+3\n'
        f"{current_line}"
    )
    values["test:core-update:notify"] = "0"
    release.revision = "b" * 40
    asyncio.run(core_update_notices.deliver_update_notices(ctx))
    assert ctx.bot.send_message.await_count == 2

    monkeypatch.setattr(core_update_notices, "image_tag", lambda: "dev")
    release.tag = "dev"
    release.version = core_updates._image_version(
        "dev", release.revision, {"io.github.3252a8.remnawave-minishop.build-tag": "v3.9.0"}
    )
    values["test:core-update:notify"] = "1"
    asyncio.run(core_update_notices.deliver_update_notices(ctx))
    assert ctx.bot.send_message.await_count == 2
    values["test:core-update:notify:dev"] = "1"
    asyncio.run(core_update_notices.deliver_update_notices(ctx))
    assert ctx.bot.send_message.await_count == 4
    assert ctx.bot.send_message.await_args.args[1] == (
        f"<b>{title}</b>\n\n"
        f'{new} — <a href="{commits}/{release.revision}">v3.9.0-dev+bbbbbbbb</a>\n'
        f"{current_line}"
    )


def test_older_dev_image_without_build_tag_shows_its_own_revision():
    assert core_updates._image_version("dev", "a" * 40, {}) == "dev+aaaaaaaa"


@pytest.mark.parametrize("mismatch", [True, False])
def test_host_checks_all_images_before_migration_and_persists_tag_only_on_success(
    tmp_path, monkeypatch, mismatch
):
    host = host_executor()
    private = tmp_path / "host"
    private.mkdir()
    deploy = tmp_path / "shop"
    deploy.mkdir()
    (deploy / ".env").write_bytes(b"IMAGE_TAG=latest\nKEEP=this\n")
    (deploy / "docker-compose.yml").write_bytes(b"enrolled")
    monkeypatch.setattr(host, "STATE", private)
    # This test runs on Windows too. Linux uses O_NOFOLLOW for the same regular files.
    if host.os.name == "nt":
        monkeypatch.setattr(host.os, "O_NOFOLLOW", 0, raising=False)
        monkeypatch.setattr(host.os, "O_NONBLOCK", 0, raising=False)
    services = {
        name: {
            "image": "example/" + name + ":" + host.MARKER,
            "environment": {"PASSWORD": "abc$$$$x"},
        }
        for name in host.SERVICES
    }
    config = {
        "directory": str(deploy),
        "model": {"services": services},
        "fingerprint": host.fingerprint(deploy),
    }
    revision = "a" * 40
    calls = []

    def inspect(*args):
        repo = args[-1].split(":")[0]
        rev = "b" * 40 if mismatch and repo.endswith("worker") else revision
        return json.dumps(
            [
                {
                    "Config": {"Labels": {"org.opencontainers.image.revision": rev}},
                    "RepoDigests": [repo + "@sha256:" + "a" * 64],
                }
            ]
        )

    monkeypatch.setattr(host, "command", inspect)
    monkeypatch.setattr(host, "private_compose", lambda file, *args: calls.append(args))
    phases: list[str] = []
    if mismatch:
        with pytest.raises(ValueError, match="Publication changed"):
            host.apply(config, "dev", revision, phases.append)
        assert phases == ["pulling"]
        assert (deploy / ".env").read_bytes() == b"IMAGE_TAG=latest\nKEEP=this\n"
    else:
        host.apply(config, "dev", revision, phases.append)
        assert phases == ["pulling", "migrating", "starting"]
        assert "--exit-code-from" in calls[1] and "--wait" in calls[2]
        assert (deploy / ".env").read_bytes() == b"IMAGE_TAG=dev\nKEEP=this\n"
        target = json.loads((private / "target.json").read_bytes())
        assert all(
            "@sha256:" in item["image"] and item["environment"]["PASSWORD"] == "abc$$$$x"
            for item in target["services"].values()
        )
    with pytest.raises(ValueError, match="Invalid update selection"):
        host.apply(config, "../unsafe", revision, phases.append)
    (deploy / ".env").write_bytes(b"CHANGED=1\n")
    with pytest.raises(ValueError, match="Deployment changed"):
        host.apply(config, "latest", revision, phases.append)


@pytest.mark.parametrize("final_phase", ["complete", "failed"])
def test_host_renews_liveness_throughout_an_update(tmp_path, monkeypatch, final_phase):
    host = host_executor()
    prefix = "example:core-update:"
    (tmp_path / "enrollment.json").write_text(
        json.dumps({"prefix": prefix, "project": "shop", "registry": "docker.io"}), encoding="utf-8"
    )
    heartbeats = Event()
    phases: list[str] = []

    def command(*args, **_kwargs):
        if args[:2] == ("docker", "ps"):
            return "a" * 12
        operation, *params = args[10:]
        if operation == "EVAL" and params[0] == host.CLAIM:
            return "dev\n" + "b" * 40
        if operation == "SET":
            assert params == [prefix + "live", "1", "EX", "30"]
            heartbeats.set()
            return "OK"
        assert operation == "EVAL"
        _, keys, live_key, job_key, ttl, phase = params
        assert (keys, live_key, job_key, ttl) == ("2", prefix + "live", prefix + "job", "30")
        phases.append(phase)
        return "0"

    def apply(_config, tag, revision, phase):
        assert (tag, revision) == ("dev", "b" * 40)
        assert heartbeats.wait(2), "A running Compose command blocked the updater heartbeat"
        phase("starting")
        if final_phase == "failed":
            raise host.DeploymentError("Update failed in test")

    class EndOfIteration(Exception):
        pass

    def stop_after_job(_interval):
        raise EndOfIteration

    monkeypatch.setattr(host, "STATE", tmp_path)
    monkeypatch.setattr(host, "POLL_INTERVAL", 0.01, raising=False)
    monkeypatch.setattr(host, "command", command)
    monkeypatch.setattr(host, "apply", apply)
    monkeypatch.setattr(host, "time", MagicMock(sleep=stop_after_job))

    with pytest.raises(EndOfIteration):
        host.serve()
    assert phases == ["starting", final_phase]


def test_installer_profile_reuses_data_inside_the_deployment_volume(tmp_path, monkeypatch):
    host = host_executor()
    directory = tmp_path / "store"
    (directory / "data").mkdir(parents=True)
    services = {name: {"volumes": []} for name in host.SERVICES}
    for service in ("backend", "worker", "migrate"):
        services[service]["volumes"].append(
            {"type": "bind", "source": str(directory / "data"), "target": "/app/data"}
        )
    services["backend"]["volumes"].append(
        {"type": "bind", "source": str(directory), "target": "/app/compose-source"}
    )
    model = {"name": "shop", "services": services}
    monkeypatch.setattr(host, "command", lambda *args: "1.45 1.45")
    host.isolate_data_subpath(model, directory)
    host.validate_mounts(model, directory)
    assert model["volumes"]["minishop-updater-data-root"]["driver_opts"]["device"] == str(directory)
    assert services["migrate"]["volumes"][0]["volume"] == {"subpath": "data", "nocopy": True}


def test_host_selects_registry_only_for_exact_official_image_references():
    host = host_executor()
    backend = f"3252a8/remnawave-minishop-backend:{host.MARKER}"
    assert host.image_registry("backend", backend) == "docker.io"
    assert host.image_registry("migrate", f"docker.io/{backend}") == "docker.io"
    assert host.image_registry("migrate", f"ghcr.io/{backend}") == "ghcr.io"
    for image in (f"mirror.example/ghcr.io/{backend}", f"ghcr.io/{backend}-other"):
        with pytest.raises(ValueError, match="Expected official Minishop images"):
            host.image_registry("backend", image)
    with pytest.raises(ValueError, match="Expected official Minishop images"):
        host.image_registry("worker", backend)


def test_host_uses_the_same_redis_database_and_namespace_as_the_application():
    host = host_executor()
    assert host.redis_settings(
        {"REDIS_URL": "redis://redis:6380/3", "REDIS_KEY_PREFIX": ":shop:"}
    ) == ("shop:core-update:", "6380", "3")
    for url in (
        "redis://elsewhere/1",
        "rediss://redis/1",
        "redis://user@redis/1",
        "redis://redis/invalid",
    ):
        with pytest.raises(ValueError):
            host.redis_settings({"REDIS_URL": url})


def test_admin_routes_require_authorization_before_contacting_registry_or_host():
    from aiohttp import web
    from aiohttp.test_utils import make_mocked_request

    from bot.app.web.admin_api_impl import core_updates as routes
    from bot.app.web.context import SETTINGS

    app = web.Application()
    app[SETTINGS] = MagicMock()

    for handler in (
        routes.admin_core_updates_route,
        routes.admin_core_check_route,
        routes.admin_core_changes_route,
        routes.admin_core_preference_route,
        routes.admin_core_apply_route,
    ):
        with pytest.raises(web.HTTPUnauthorized):
            asyncio.run(handler(make_mocked_request("POST", "/api/admin/core-updates", app=app)))
