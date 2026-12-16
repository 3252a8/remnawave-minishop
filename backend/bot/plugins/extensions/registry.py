"""Process-local, atomic registrations belonging to active plugin identities."""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy.sql.elements import ColumnElement

from .contracts import ExtensionContributions, ExtensionError

IDENTIFIER = re.compile(r"[a-z][a-z0-9_-]{0,63}\Z")
PERMISSIONS = frozenset({"rewards.balance", "rewards.days", "rewards.traffic", "rewards.codes"})


def identifier(value: str) -> str:
    if not IDENTIFIER.fullmatch(value):
        raise ExtensionError("invalid_extension_identifier", 400)
    return value


def split_key(value: str) -> tuple[str, str]:
    parts = value.split(":")
    if len(parts) != 2:
        raise ExtensionError("invalid_extension_key", 400)
    return identifier(parts[0]), identifier(parts[1])


def _valid_label(label: str) -> bool:
    return isinstance(label, str) and 1 <= len(label.strip()) <= 200


def _validate_user_table(value: ExtensionContributions) -> None:
    for collection in (value.admin_user_columns, value.admin_user_filters):
        if len(collection) > 32:
            raise ExtensionError("too_many_admin_user_table_contributions")
        for item in collection:
            if not _valid_label(item.label) or (
                type(item.order) is not int or not -10000 <= item.order <= 10000
            ):
                raise ExtensionError("invalid_admin_user_table_contribution")
    for column in value.admin_user_columns:
        if not callable(column.resolve):
            raise ExtensionError("invalid_admin_user_column")
    for user_filter in value.admin_user_filters:
        if not callable(user_filter.predicate) or not 1 <= len(user_filter.options) <= 50:
            raise ExtensionError("invalid_admin_user_filter")
        option_ids: set[str] = set()
        for option in user_filter.options:
            option_id = identifier(option.id)
            if option_id in option_ids or not _valid_label(option.label):
                raise ExtensionError("invalid_admin_user_filter_option")
            option_ids.add(option_id)


@dataclass(frozen=True)
class RegisteredExtension:
    version: str
    contributions: ExtensionContributions


class ExtensionRegistry:
    def __init__(self) -> None:
        self._owners: dict[str, RegisteredExtension] = {}

    def register(self, owner: str, version: str, value: ExtensionContributions) -> None:
        identifier(owner)
        if owner == "core":
            raise ExtensionError("reserved_extension_owner")
        if owner in self._owners:
            raise ExtensionError("duplicate_extension_owner")
        if not value.permissions <= PERMISSIONS:
            raise ExtensionError("unknown_extension_permission")
        for collection in (
            value.guides,
            value.resources,
            value.products,
            value.jobs,
            value.backups,
            value.storage,
            value.message_shortcodes,
            value.login_providers,
            value.admin_user_columns,
            value.admin_user_filters,
            value.support_categories,
            value.broadcast_channels,
        ):
            seen: set[str] = set()
            for item in collection:
                identifier(item.id)
                if item.id in seen:
                    raise ExtensionError("duplicate_extension_identifier")
                seen.add(item.id)
        if len(value.broadcast_channels) > 16 or any(
            not _valid_label(channel.label)
            or (channel.label_key is not None and not _valid_label(channel.label_key))
            or not callable(channel.recipients)
            or not callable(channel.send)
            or (channel.prepare is not None and not callable(channel.prepare))
            or (channel.on_result is not None and not callable(channel.on_result))
            for channel in value.broadcast_channels
        ):
            raise ExtensionError("invalid_broadcast_channels")
        _validate_user_table(value)
        if len(value.support_categories) > 32 or any(
            not _valid_label(category.label)
            or (category.label_key is not None and not _valid_label(category.label_key))
            for category in value.support_categories
        ):
            raise ExtensionError("invalid_support_categories")
        for provider in value.login_providers:
            if (
                not isinstance(provider.name, str)
                or not 1 <= len(provider.name.strip()) <= 100
                or not callable(provider.start)
            ):
                raise ExtensionError("invalid_extension_login_provider")
        if len(value.message_shortcodes) > 128:
            raise ExtensionError("too_many_message_shortcodes")
        for shortcode in value.message_shortcodes:
            if (
                not isinstance(shortcode.description_key, str)
                or not 1 <= len(shortcode.description_key) <= 200
                or shortcode.cost not in {"db", "panel"}
                or not callable(shortcode.resolve)
            ):
                raise ExtensionError("invalid_message_shortcode")
        jobs = {job.id for job in value.jobs}
        for job in value.jobs:
            if not 1 <= job.timeout_seconds <= 3600 or not 1 <= job.max_attempts <= 100:
                raise ExtensionError("invalid_extension_job_limits")
            if job.interval_seconds is not None and job.interval_seconds < 60:
                raise ExtensionError("invalid_extension_job_interval")
        event_keys: set[tuple[str, str]] = set()
        for event in value.events:
            if event.enabled_when is not None and not isinstance(event.enabled_when, ColumnElement):
                raise ExtensionError("invalid_extension_subscription")
            if event.job not in jobs or not event.event or len(event.event) > 128:
                raise ExtensionError("invalid_extension_subscription")
            key = (event.event, event.job)
            if key in event_keys:
                raise ExtensionError("duplicate_extension_subscription")
            event_keys.add(key)
        for product in value.products:
            if not product.terms_versions or any(version < 1 for version in product.terms_versions):
                raise ExtensionError("invalid_extension_terms_versions")
        if any(item.version < 1 for item in value.backups):
            raise ExtensionError("invalid_extension_backup_version")
        self._owners[owner] = RegisteredExtension(str(version), value)
        if self is _registry:
            _configure_payment_events(self)

    def owners(self) -> dict[str, RegisteredExtension]:
        return dict(sorted(self._owners.items()))

    def require(self, owner: str) -> RegisteredExtension:
        try:
            return self._owners[owner]
        except KeyError as exc:
            raise ExtensionError("extension_unavailable", 503) from exc

    def permit(self, owner: str, permission: str) -> None:
        if permission not in self.require(owner).contributions.permissions:
            raise ExtensionError("extension_permission_denied", 403)


_registry = ExtensionRegistry()


def get_registry() -> ExtensionRegistry:
    return _registry


def set_registry(registry: ExtensionRegistry) -> None:
    global _registry
    _registry = registry
    _configure_payment_events(registry)


def _configure_payment_events(registry: ExtensionRegistry) -> None:
    from db.dal.extension_dal import PaymentSubscriber, configure_payment_subscribers

    subscribers: list[PaymentSubscriber] = []
    for owner, entry in registry.owners().items():
        jobs = {job.id: job for job in entry.contributions.jobs}
        subscribers.extend(
            (
                owner,
                subscription.job,
                jobs[subscription.job].max_attempts,
                subscription.enabled_when,
            )
            for subscription in entry.contributions.events
            if subscription.event == "payment.succeeded"
        )
    configure_payment_subscribers(tuple(subscribers))
