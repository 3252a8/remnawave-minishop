from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from bot.middlewares.i18n import JsonI18n
from bot.services.backup_worker import BackupWorker
from bot.services.help_starters import help_starters
from config import documents
from config.document_help import (
    HelpTopicLayout,
    add_help_starters,
    help_article_title,
    help_is_enabled,
    load_help,
    published_help,
    published_help_article,
    save_help_layout,
    set_help_article_enabled,
)
from config.document_help_file import (
    HelpArticle,
    HelpLink,
    HelpTopic,
    normalize_help_link,
    read_help_index,
)
from config.document_storage import DocumentTextRequiredError
from config.documents import (
    DocumentConflictError,
    DocumentError,
    DocumentMetadata,
    DocumentNotFoundError,
    DocumentStorageError,
    HelpPlacement,
    create_document,
    delete_document,
    get_document,
    list_documents,
    update_document,
)
from tests.support.settings_stub import settings_stub

REPO_ROOT = Path(__file__).resolve().parents[2]
CONNECT = HelpTopic(id="connect", title="Connecting", icon="Plug")
DEVICES = HelpTopic(id="devices", title="Devices", icon="Smartphone")


def _metadata(slug: str) -> DocumentMetadata:
    return DocumentMetadata(title=slug.replace("-", " ").title(), slug=slug)


def _add(root: Path, slug: str, topic: HelpTopic = CONNECT, *, enabled: bool = True) -> None:
    create_document(
        root,
        _metadata(slug),
        f"# {slug}",
        placement=HelpPlacement(
            HelpArticle(slug=slug, topic=topic.id, action="install", enabled=enabled)
        ),
    )


def _save_layout(root: Path, layout: list[HelpTopicLayout]) -> None:
    save_help_layout(root, layout, load_help(root).revision)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    _save_layout(tmp_path, [HelpTopicLayout(CONNECT, ()), HelpTopicLayout(DEVICES, ())])
    return tmp_path


def _help_file(root: Path) -> Path:
    return root / "data" / "docs" / "help.json"


def _slugs(root: Path) -> list[str]:
    return [entry.document.slug for entry in load_help(root).entries]


def test_public_help_reads_only_the_requested_visible_bodies(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _add(root, "first")
    _add(root, "second")
    _add(root, "draft", enabled=False)
    create_document(root, _metadata("other"), "Unrelated")
    reads: list[str] = []
    read: Callable[[Path, str, str], str | None] = documents._read_markdown

    def track(app_root: Path, slug: str, body_name: str) -> str | None:
        reads.append(slug)
        return read(app_root, slug, body_name)

    monkeypatch.setattr(documents, "_read_markdown", track)
    assert len(published_help(root).entries) == 2
    assert sorted(reads) == ["first", "second"]
    reads.clear()
    assert published_help_article(root, "draft") is None
    assert published_help_article(root, "second") is not None
    assert reads == ["second"]
    reads.clear()
    assert get_document(root, "other") is not None
    assert reads == ["other"]


def test_legal_documents_stay_out_of_help_even_with_an_older_client(root: Path) -> None:
    legal = DocumentMetadata(title="Terms", slug="terms", role="user_agreement")
    placement = HelpPlacement(HelpArticle(slug="terms", topic=CONNECT.id, enabled=True))
    with pytest.raises(DocumentError):
        create_document(root, legal, "Terms", placement=placement)
    _add(root, "terms")
    update_document(root, "terms", legal, "New terms")
    assert not load_help(root).entries
    assert published_help_article(root, "terms") is None
    assert get_document(root, "terms") is not None


def test_help_lives_in_its_own_file_and_leaves_the_document_index_as_it_was(root: Path) -> None:
    _add(root, "install")

    index = json.loads((root / "data" / "docs" / "index.json").read_text(encoding="utf-8"))
    stored = json.loads(_help_file(root).read_text(encoding="utf-8"))

    assert set(index) == {"version", "documents", "legacy_imported_roles"}
    assert set(index["documents"][0]) == {
        "title",
        "slug",
        "role",
        "show_in_settings",
        "show_in_sidebar",
        "group_title",
        "sort_order",
        "body",
    }
    assert stored["topics"][0] == {"id": "connect", "title": "Connecting", "icon": "Plug"}
    assert stored["articles"] == [
        {"slug": "install", "topic": "connect", "action": "install", "enabled": True}
    ]


def test_help_follows_a_renamed_and_a_deleted_document(root: Path) -> None:
    for slug in ("install", "no-sites", "move"):
        _add(root, slug)

    update_document(root, "no-sites", _metadata("guides/no-sites"), "# New")
    assert _slugs(root) == ["install", "guides/no-sites", "move"]
    assert published_help_article(root, "no-sites") is None

    delete_document(root, "install")
    assert _slugs(root) == ["guides/no-sites", "move"]


def test_document_edited_by_an_older_release_does_not_break_the_help(root: Path) -> None:
    _add(root, "install")
    _add(root, "move")
    index_path = root / "data" / "docs" / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    # An older release knows nothing about help.json: it deletes and creates freely.
    index["documents"] = [item for item in index["documents"] if item["slug"] != "install"]
    index_path.write_text(json.dumps(index), encoding="utf-8")

    assert _slugs(root) == ["move"]
    set_help_article_enabled(root, "move", False)
    assert [article.slug for article in read_help_index(root).articles] == ["move"]


@pytest.mark.parametrize("content", ["{", '{"version": 2}', '{"version": 1, "topics": 1}'])
def test_unreadable_help_never_stops_documents(root: Path, content: str) -> None:
    _add(root, "install")
    _help_file(root).write_text(content, encoding="utf-8")

    with pytest.raises(DocumentStorageError):
        load_help(root)
    assert help_is_enabled(root) is False
    assert [document.slug for document in list_documents(root)] == ["install"]
    update_document(root, "install", _metadata("setup"), "# Setup")
    create_document(root, _metadata("terms"), "# Terms")
    # A client may say of a plain document that it is out of the help.
    out = HelpPlacement(article=None)
    update_document(root, "terms", _metadata("terms"), "# Typo", placement=out)
    create_document(root, _metadata("about"), "# About", placement=out)
    delete_document(root, "terms")
    assert get_document(root, "setup") is not None
    assert _help_file(root).read_text(encoding="utf-8") == content
    # A change of the help itself must not overwrite what could not be read.
    with pytest.raises(DocumentStorageError):
        _add(root, "another")
    assert get_document(root, "another") is None


def test_unknown_action_of_a_newer_release_reads_as_no_button(root: Path) -> None:
    _add(root, "install")
    stored = json.loads(_help_file(root).read_text(encoding="utf-8"))
    for button in (
        {"action": "teleport"},
        {"action": "link"},
        {"action": "link", "link": {"label": "X", "url": "javascript:alert(1)"}},
    ):
        stored["articles"][0].update(button)
        _help_file(root).write_text(json.dumps(stored), encoding="utf-8")
        article = load_help(root).entries[0].article
        assert (article.action, article.link) == ("none", None)


def test_own_link_is_stored_with_the_article_and_survives_other_changes(root: Path) -> None:
    link = normalize_help_link(label="  Our   channel ", url="@our_channel")
    assert link == HelpLink(label="Our channel", url="https://t.me/our_channel")
    create_document(
        root,
        _metadata("channel"),
        "# Channel",
        placement=HelpPlacement(HelpArticle("channel", "connect", "link", True, link)),
    )

    set_help_article_enabled(root, "channel", False)
    _save_layout(root, [HelpTopicLayout(DEVICES, ("channel",))])
    update_document(root, "channel", _metadata("news"), "# News")

    assert load_help(root).entries[0].article == HelpArticle("news", "devices", "link", False, link)
    for article in (
        HelpArticle("news", "devices", "link"),
        HelpArticle("news", "devices", "renew", link=link),
    ):
        with pytest.raises(DocumentError):
            update_document(
                root, "news", _metadata("news"), "# News", placement=HelpPlacement(article)
            )


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://example.test/a?b=1#c", "https://example.test/a?b=1#c"),
        ("t.me/shop", "https://t.me/shop"),
        ("tg://resolve?domain=shop&start=x", "tg://resolve?domain=shop&start=x"),
        ("http://example.test", None),
        ("javascript:alert(1)", None),
        ("data:text/html,x", None),
        ("tg://", None),
        ("tg://resolve?domain=a b", None),
        ("https://user:pass@example.test", None),
        ("/support", None),
        ("", None),
        ("https://example.test/" + "a" * 2048, None),
    ],
)
def test_own_link_opens_only_https_and_telegram(url: str, expected: str | None) -> None:
    if expected is None:
        with pytest.raises(DocumentError):
            normalize_help_link(label="Open", url=url)
    else:
        assert normalize_help_link(label="Open", url=url).url == expected


def test_article_without_a_text_cannot_be_shown(root: Path) -> None:
    shown = HelpPlacement(HelpArticle(slug="draft", topic="connect", enabled=True))
    with pytest.raises(DocumentTextRequiredError):
        create_document(root, _metadata("draft"), " \n", placement=shown)
    assert get_document(root, "draft") is None

    create_document(
        root,
        _metadata("draft"),
        "",
        placement=HelpPlacement(HelpArticle(slug="draft", topic="connect")),
    )
    with pytest.raises(DocumentTextRequiredError):
        set_help_article_enabled(root, "draft", True)
    with pytest.raises(DocumentTextRequiredError):
        update_document(root, "draft", _metadata("draft"), "", placement=shown)


def test_new_topic_is_created_with_its_article_or_not_at_all(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def add(slug: str, topic: HelpTopic) -> None:
        create_document(
            root,
            _metadata(slug),
            "# Text",
            placement=HelpPlacement(HelpArticle(slug, topic.id, enabled=True), new_topic=topic),
        )

    def topics() -> list[tuple[str, str]]:
        return [(topic.id, topic.title) for topic in load_help(root).topics]

    before = topics()
    routers = HelpTopic("routers", "Routers", "Router")

    def fail(*_: object) -> None:
        raise DocumentStorageError("simulated index failure")

    with monkeypatch.context() as patch:
        patch.setattr(documents, "_write_records", fail)
        with pytest.raises(DocumentStorageError):
            add("setup", routers)
    with pytest.raises(DocumentConflictError):
        create_document(root, _metadata("taken"), "x")
        add("taken", routers)
    assert topics() == before

    add("setup", routers)
    # Another administrator has just made the same topic, or another one with this id.
    add("firmware", HelpTopic("routers-new", "routers", "Plug"))
    add("office", HelpTopic("routers", "Office routers", "Plug"))
    assert topics() == [*before, ("routers", "Routers"), ("routers-2", "Office routers")]
    places = {entry.document.slug: entry.article.topic for entry in load_help(root).entries}
    assert places == {"setup": "routers", "firmware": "routers", "office": "routers-2"}


def test_document_at_the_address_of_a_deleted_article_is_not_in_the_help(root: Path) -> None:
    for slug in ("install", "speed", "move"):
        _add(root, slug)
    index_path = root / "data" / "docs" / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    index["documents"] = [item for item in index["documents"] if item["slug"] == "move"]
    index_path.write_text(json.dumps(index), encoding="utf-8")

    create_document(root, _metadata("install"), "# Another page")
    assert _slugs(root) == ["move"]
    update_document(
        root,
        "move",
        _metadata("speed"),
        "# Text",
        placement=HelpPlacement(HelpArticle("speed", "connect")),
    )
    assert _slugs(root) == ["speed"]


def test_article_with_a_damaged_body_keeps_its_place(root: Path) -> None:
    for slug in ("install", "speed", "move"):
        _add(root, slug)
    stored = json.loads((root / "data" / "docs" / "index.json").read_text(encoding="utf-8"))
    body = next(item["body"] for item in stored["documents"] if item["slug"] == "speed")
    path = root / "data" / "docs" / "bodies" / body
    text = path.read_bytes()
    path.unlink()

    assert _slugs(root) == ["install", "move"]
    set_help_article_enabled(root, "install", False)
    _save_layout(
        root, [HelpTopicLayout(DEVICES, ("move",)), HelpTopicLayout(CONNECT, ("install",))]
    )
    with pytest.raises(DocumentNotFoundError):
        set_help_article_enabled(root, "speed", False)

    path.write_bytes(text)
    articles = {entry.document.slug: entry.article for entry in load_help(root).entries}
    assert list(articles) == ["move", "install", "speed"]
    assert (articles["speed"].topic, articles["speed"].enabled) == ("connect", True)

    # Its topic looks empty to the owner, so it can be removed.
    path.unlink()
    _save_layout(root, [HelpTopicLayout(DEVICES, ("install", "move"))])
    path.write_bytes(text)
    assert _slugs(root) == ["install", "move"]


def test_order_made_from_an_outdated_list_is_refused(root: Path) -> None:
    for slug in ("install", "move"):
        _add(root, slug)
    order = [HelpTopicLayout(DEVICES, ()), HelpTopicLayout(CONNECT, ("move", "install"))]

    def both(connect: HelpTopic, *more: HelpTopic) -> list[HelpTopicLayout]:
        return [
            HelpTopicLayout(connect, ("install", "move")),
            *(HelpTopicLayout(topic, ()) for topic in (DEVICES, *more)),
        ]

    for change in (
        both(HelpTopic("connect", "Start", "Plug")),
        both(HelpTopic("connect", "Start", "Rocket")),
        both(HelpTopic("connect", "Start", "Rocket"), HelpTopic("new", "New", "Plug")),
    ):
        outdated = load_help(root).revision
        _save_layout(root, change)
        stored = _help_file(root).read_bytes()
        with pytest.raises(DocumentConflictError):
            save_help_layout(root, order, outdated)
        assert _help_file(root).read_bytes() == stored
    # A switch does not make the order outdated.
    revision = load_help(root).revision
    set_help_article_enabled(root, "move", False)
    assert load_help(root).revision == revision


def test_failed_document_write_restores_the_help(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _add(root, "install")
    before = _help_file(root).read_bytes()

    def fail(*_: object) -> None:
        raise DocumentStorageError("simulated index failure")

    with monkeypatch.context() as patch:
        patch.setattr(documents, "_write_records", fail)
        with pytest.raises(DocumentStorageError):
            update_document(root, "install", _metadata("setup"), "# Setup")
        with pytest.raises(DocumentStorageError):
            _add(root, "move")
    assert _help_file(root).read_bytes() == before
    assert _slugs(root) == ["install"]


def test_placement_moves_keeps_and_takes_out_an_article(root: Path) -> None:
    for slug in ("install", "no-sites", "move"):
        _add(root, slug)

    # The same topic keeps the place, another topic appends, no placement changes nothing.
    update_document(
        root,
        "install",
        _metadata("install"),
        "# Edited",
        placement=HelpPlacement(HelpArticle(slug="install", topic="connect", enabled=False)),
    )
    assert _slugs(root) == ["install", "no-sites", "move"]
    update_document(
        root,
        "install",
        _metadata("setup"),
        "# Edited",
        placement=HelpPlacement(HelpArticle(slug="setup", topic="devices")),
    )
    assert _slugs(root) == ["no-sites", "move", "setup"]
    update_document(root, "move", _metadata("move"), "# Edited")
    assert _slugs(root) == ["no-sites", "move", "setup"]
    update_document(
        root, "move", _metadata("move"), "# Edited", placement=HelpPlacement(article=None)
    )
    assert _slugs(root) == ["no-sites", "setup"]
    with pytest.raises(DocumentError):
        update_document(
            root,
            "move",
            _metadata("move"),
            "# Edited",
            placement=HelpPlacement(HelpArticle(slug="move", topic="missing")),
        )


def test_layout_reorders_moves_and_removes_only_empty_topics(root: Path) -> None:
    for slug in ("install", "no-sites", "move"):
        _add(root, slug)

    _save_layout(
        root,
        [
            HelpTopicLayout(DEVICES, ("move",)),
            HelpTopicLayout(CONNECT, ("no-sites", "install")),
        ],
    )
    contents = load_help(root)
    assert [topic.id for topic in contents.topics] == ["devices", "connect"]
    assert [(entry.document.slug, entry.article.topic) for entry in contents.entries] == [
        ("move", "devices"),
        ("no-sites", "connect"),
        ("install", "connect"),
    ]
    assert all(entry.article.enabled for entry in contents.entries)

    for layout in (
        [HelpTopicLayout(CONNECT, ("no-sites", "install"))],
        [HelpTopicLayout(CONNECT, ("no-sites", "install", "move", "move"))],
        [HelpTopicLayout(CONNECT, ("no-sites", "install", "move", "unknown"))],
    ):
        with pytest.raises(DocumentConflictError):
            _save_layout(root, layout)
    _save_layout(root, [HelpTopicLayout(CONNECT, ("no-sites", "install", "move"))])
    assert [topic.id for topic in load_help(root).topics] == ["connect"]


def test_customers_see_only_written_articles_that_are_switched_on(root: Path) -> None:
    _add(root, "install", enabled=False)
    assert help_is_enabled(root) is False
    assert published_help(root).topics == ()

    set_help_article_enabled(root, "install", True)
    assert help_is_enabled(root) is True
    assert [topic.id for topic in published_help(root).topics] == ["connect"]
    document = published_help_article(root, "install")
    assert document is not None and document.title == "Install"
    assert published_help_article(root, "../install") is None

    update_document(root, "install", _metadata("install"), "  ")
    assert published_help(root).entries == ()
    # A ticket keeps the title of an article that is no longer shown.
    assert help_article_title(root, "install") == "Install"
    assert help_article_title(root, "missing") is None
    with pytest.raises(DocumentNotFoundError):
        set_help_article_enabled(root, "missing", True)


@pytest.mark.parametrize("language", ["ru", "en"])
def test_starters_are_translated_added_once_and_switched_off(tmp_path: Path, language: str) -> None:
    starters = help_starters(JsonI18n(str(REPO_ROOT / "locales")), language)
    assert len(starters) == 8
    for starter in starters:
        assert "admin_help" not in starter.title + starter.markdown + starter.topic.title
        assert "1. " in starter.markdown

    assert add_help_starters(tmp_path, starters) == 8
    contents = load_help(tmp_path)
    assert [topic.id for topic in contents.topics] == ["connect", "payment", "devices", "traffic"]
    assert not any(entry.article.enabled for entry in contents.entries)
    assert published_help(tmp_path).entries == ()
    assert add_help_starters(tmp_path, starters) == 0


def test_starters_skip_what_exists_by_address_or_title(tmp_path: Path) -> None:
    starters = help_starters(JsonI18n(str(REPO_ROOT / "locales")), "en")
    create_document(tmp_path, _metadata(starters[0].slug), "# Mine")
    create_document(
        tmp_path, DocumentMetadata(title=starters[5].title.upper(), slug="my-device"), "# Mine"
    )

    assert add_help_starters(tmp_path, starters) == 6
    own = get_document(tmp_path, starters[0].slug)
    assert own is not None and own.markdown == "# Mine"
    # Its only article exists already, so the topic would have been empty.
    assert "devices" not in [topic.id for topic in load_help(tmp_path).topics]


def test_backup_of_the_compose_folder_includes_the_help(root: Path, tmp_path: Path) -> None:
    _add(root, "install")
    (root / "docker-compose.yml").write_text("services: {}", encoding="utf-8")
    worker = object.__new__(BackupWorker)
    worker.settings = settings_stub(
        BACKUP_COMPOSE_SOURCE_DIR=str(root),
        BACKUP_COMPOSE_EXCLUDE_DIRS="",
        WEBAPP_THEMES_DIR=str(root / "data" / "themes"),
    )
    target = tmp_path.parent / f"{tmp_path.name}-staged"

    worker._stage_compose_source(target, [])

    for name in ("index.json", "help.json"):
        assert (target / "data" / "docs" / name).read_bytes() == (
            root / "data" / "docs" / name
        ).read_bytes()
