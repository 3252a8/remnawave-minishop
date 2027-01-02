"""Typed response DTOs for admin endpoints with dynamic service payloads."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, cast

from pydantic import ConfigDict, Field

from bot.app.web.http_contracts import HttpResponseModel
from bot.services.backup_restore_service import (
    BackupArchiveInfo,
    BackupArchiveSummary,
    BackupRestoreResult,
)
from bot.services.backup_worker import BackupResult
from config.webapp_themes_config import WebappThemesConfig


class AdminBackupArchiveOut(HttpResponseModel):
    name: str
    size_bytes: int
    modified_at: str
    created_at: str | None = None
    created_at_local: str | None = None
    has_database: bool
    has_compose: bool
    source_panel_api_url: str | None = None
    current_panel_api_url: str | None = None
    database_name: str | None = None
    compose_files_count: int
    warnings: list[str] = Field(default_factory=list)
    manifest: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def from_archive(
        cls, archive: BackupArchiveInfo, current_panel_api_url: str | None = None
    ) -> AdminBackupArchiveOut:
        payload = archive.to_payload()
        source_panel_api_url = archive.manifest.get("panel_origin_url")
        payload["source_panel_api_url"] = (
            source_panel_api_url if isinstance(source_panel_api_url, str) else None
        )
        payload["current_panel_api_url"] = current_panel_api_url
        # Per-file checksums are only needed while validating a restore and make
        # the archive listing grow with every file stored in every backup.
        payload["manifest"] = {
            key: value for key, value in archive.manifest.items() if key != "archive"
        }
        return cls.model_validate(payload)


class AdminBackupArchiveSummaryOut(HttpResponseModel):
    name: str
    size_bytes: int
    modified_at: str

    @classmethod
    def from_summary(cls, summary: BackupArchiveSummary) -> AdminBackupArchiveSummaryOut:
        return cls(
            name=summary.name,
            size_bytes=summary.size_bytes,
            modified_at=summary.modified_at.isoformat(),
        )


class AdminBackupCreateResultOut(HttpResponseModel):
    archive_name: str
    archive_path: str
    started_at: str
    completed_at: str
    db_dump_included: bool
    compose_files_count: int
    size_bytes: int
    warnings: list[str] = Field(default_factory=list)

    @classmethod
    def from_result(cls, result: BackupResult) -> AdminBackupCreateResultOut:
        return cls.model_validate(result.to_payload())


class AdminBackupRestoreResultOut(HttpResponseModel):
    archive_name: str
    started_at: str
    completed_at: str
    database_restored: bool
    compose_files_restored: int
    compose_target_dir: str | None = None
    compose_pre_restore_archive: str | None = None
    database_pre_restore_archive: str | None = None
    database_migrations_applied: list[str] = Field(default_factory=list)
    database_sequences_normalized: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @classmethod
    def from_result(cls, result: BackupRestoreResult) -> AdminBackupRestoreResultOut:
        return cls.model_validate(result.to_payload())


class AdminBackupsListOut(HttpResponseModel):
    backup_dir: str
    archives: list[AdminBackupArchiveSummaryOut]


class AdminBackupDetailOut(HttpResponseModel):
    archive: AdminBackupArchiveOut


class AdminBackupCreateOut(HttpResponseModel):
    result: AdminBackupCreateResultOut
    archive: AdminBackupArchiveOut


class AdminBackupUploadOut(HttpResponseModel):
    archive: AdminBackupArchiveOut


class AdminBackupRestoreJobOut(HttpResponseModel):
    id: str
    archive_name: str
    status: str
    error: str | None = None


class AdminBackupRestoreOut(HttpResponseModel):
    result: AdminBackupRestoreResultOut | None = None
    job: AdminBackupRestoreJobOut | None = None
    status_token: str | None = None


class AdminBackupRestoreStatusOut(HttpResponseModel):
    job: AdminBackupRestoreJobOut


class AdminBroadcastAudienceOut(HttpResponseModel):
    target: str
    label_key: str
    fallback_label: str
    order: int = 100
    available: bool = True
    group_label_key: str | None = None
    group_fallback_label: str | None = None
    icon: str | None = None


class AdminBroadcastChannelOut(HttpResponseModel):
    key: str
    label: str
    label_key: str | None = None


class AdminBroadcastAudienceCountsOut(HttpResponseModel):
    plugin_channels: list[AdminBroadcastChannelOut] = Field(default_factory=list)
    counts: dict[str, int | None]
    audiences: list[AdminBroadcastAudienceOut] = Field(default_factory=list)
    email_enabled: bool = False


class AdminBroadcastButtonOut(HttpResponseModel):
    kind: str
    label: str = ""
    url: str = ""
    promo_code: str = ""
    section: str = ""
    labels: dict[str, str] = Field(default_factory=dict)
    icon_custom_emoji_id: str | None = None
    icon_emoji: str = ""
    platform: str = Field(default_factory=str)
    app: str = Field(default_factory=str)


class AdminBroadcastOut(HttpResponseModel):
    survey_id: int | None = None
    broadcast_id: int
    status: str
    target: str
    targets: list[str] = Field(default_factory=list)
    channels: list[str]
    exclude_blocked_telegram: bool = False
    texts: dict[str, str]
    email_subjects: dict[str, str]
    buttons: list[AdminBroadcastButtonOut]
    image_id: str | None = None
    scheduled_at: datetime
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    updated_at: datetime
    recipient_count: int = 0
    total_deliveries: int = 0
    successful_deliveries: int = 0
    failed_deliveries: int = 0
    telegram_sent: int = 0
    telegram_failed: int = 0
    email_sent: int = 0
    email_failed: int = 0
    channel_stats: dict[str, dict[str, int]] = Field(default_factory=dict)
    last_error: str | None = None


class AdminBroadcastCreateOut(HttpResponseModel):
    broadcast: AdminBroadcastOut
    queued: int = 0
    failed: int = 0
    email_queued: int = 0
    target: str
    channels: list[str]


class AdminBroadcastListOut(HttpResponseModel):
    drafts: list[AdminBroadcastOut] = Field(default_factory=list)
    broadcasts: list[AdminBroadcastOut]


class AdminBroadcastFailureOut(HttpResponseModel):
    delivery_id: int
    user_id: int
    channel: str
    error: str
    finished_at: datetime | None = None


class AdminBroadcastFailuresOut(HttpResponseModel):
    total: int
    failures: list[AdminBroadcastFailureOut]


class AdminBroadcastDeleteOut(HttpResponseModel):
    deleted: bool = True
    broadcast_id: int


class AdminBroadcastShortcodeOut(HttpResponseModel):
    name: str
    cost: str
    description: str
    owner: str | None = None


class AdminBroadcastShortcodesOut(HttpResponseModel):
    shortcodes: list[AdminBroadcastShortcodeOut]
    allowed_tags: list[str]


class AdminBroadcastPreviewOut(HttpResponseModel):
    rendered_text: str = ""
    rendered_subject: str | None = None
    unknown_shortcodes: list[str] = Field(default_factory=list)
    length: int = 0
    sent: bool = False


class AdminPanelInternalSquadOut(HttpResponseModel):
    uuid: str
    name: str
    members_count: int | float | str | bool | None = None
    active_inbounds_count: int | float | str | bool | None = None


class AdminTributeSubscriptionPeriodOut(HttpResponseModel):
    period_id: int
    period: str
    price: float
    # ``null`` for a period Minishop cannot sell recurrently (weekly, trial…).
    months: int | None = None


class AdminTributeSubscriptionOut(HttpResponseModel):
    subscription_id: int
    name: str
    currency: str
    periods: list[AdminTributeSubscriptionPeriodOut] = Field(default_factory=list)


class AdminTributeProductOut(HttpResponseModel):
    product_id: int
    name: str
    type: str
    status: str
    price: float
    currency: str
    link: str | None = None


class AdminSyncResultOut(HttpResponseModel):
    status: str


class AdminSyncOut(HttpResponseModel):
    result: AdminSyncResultOut


class AdminThemesOut(HttpResponseModel):
    generation: int = 0
    exists: bool
    themes_dir: str
    catalog: WebappThemesConfig

    def to_legacy_payload(self) -> dict[str, Any]:
        payload = cast(dict[str, Any], self.model_dump(mode="json"))
        payload["catalog"] = self.catalog.model_dump(mode="json", exclude_none=True)
        return payload


class AdminSettingChoiceOut(HttpResponseModel):
    value: Any
    label: str
    i18n_label_key: str | None = None


class AdminPaymentMethodOrderOptionOut(HttpResponseModel):
    id: str
    label: str
    provider_id: str
    provider_label: str
    enabled: bool
    admin_only: bool
    known: bool


class AdminSettingsFieldOut(HttpResponseModel):
    model_config = ConfigDict(extra="allow")

    key: str
    type: str
    section: str
    section_order: int
    subsection: str | None = None
    label: str
    description: str | None = None
    i18n_label_key: str | None = None
    i18n_description_key: str | None = None
    i18n_subsection_key: str | None = None
    i18n_placeholder_key: str | None = None
    placeholder: str | None = None
    optional: bool
    secret: bool
    min: float | None = None
    max: float | None = None
    choices: list[AdminSettingChoiceOut] | None = None
    payment_method_options: list[AdminPaymentMethodOrderOptionOut] | None = None
    mutually_exclusive_key: str | None = None
    money_minor: bool | None = None
    currency: str | None = None
    default: Any = None
    webhook_path: str | None = None
    webhook_requires_base_url: bool | None = None
    webhook_hint_i18n_key: str | None = None
    webhook_hint: str | None = None
    provider_id: str | None = None
    provider_label: str | None = None
    provider_info_url: str | None = None
    provider_logo_url: str | None = None
    value: Any = None
    overridden: bool | None = None
    value_source: str | None = None
    updated_at: str | None = None
    source: str | None = None
    read_error: str | None = None
    has_value: bool | None = None
    env_value: Any = Field(
        default=None, description="What the reset of a value saved in the panel returns to."
    )
    env_has_value: bool | None = Field(
        default=None, description="The same for a secret: whether the environment has one."
    )
    inactive: bool | None = Field(
        default=None, description="The server does not follow this switch: .env forbids it."
    )
    webhook_base_url_configured: bool | None = None
    webhook_url: str | None = None


class AdminSettingsSectionOut(HttpResponseModel):
    id: str
    order: int
    fields: list[AdminSettingsFieldOut]


class RequiredChannelDiagnostics(HttpResponseModel):
    channel_id: int | None = None
    status: Literal["disabled", "available", "missing_rights", "unavailable"]
    checked_at: str | None = None


class AdminSettingsOut(HttpResponseModel):
    required_channel_diagnostics: RequiredChannelDiagnostics | None = None
    sections: list[AdminSettingsSectionOut]
    features: list[str]
    partner_encryption_available: bool


class AdminTranslationLanguageOut(HttpResponseModel):
    code: str
    label: str
    flag: str
    base: bool


class AdminTranslationValueOut(HttpResponseModel):
    base: str
    fallback: str
    effective: str
    override: str
    overridden: bool
    updated_at: str | None = None
    updated_by: int | None = None


class AdminTranslationItemOut(HttpResponseModel):
    key: str
    audience: str
    values: dict[str, AdminTranslationValueOut]


class AdminTranslationCountsOut(HttpResponseModel):
    keys: int
    overrides: int


class AdminTranslationGroupOut(HttpResponseModel):
    id: str
    title: str
    description: str
    audience: str
    title_key: str
    description_key: str
    plugin: str | None = None
    path: list[str] = Field(default_factory=list)
    path_keys: list[str] = Field(default_factory=list)
    items: list[AdminTranslationItemOut]
    counts: dict[str, AdminTranslationCountsOut] | None = Field(default_factory=lambda: None)


class AdminTranslationsOut(HttpResponseModel):
    languages: list[AdminTranslationLanguageOut]
    groups: list[AdminTranslationGroupOut]
    path: str
    override_count: int
