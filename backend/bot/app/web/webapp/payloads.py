from typing import Annotated, Any, Literal, cast

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
)

from bot.plugins.extensions.support_categories import validate_support_category
from bot.services.activation_code_input import ActivationCodeString
from bot.services.email_auth_service import normalize_email
from config.document_storage import MAX_DOCUMENT_SLUG_LENGTH

PasswordAuthString = Annotated[str, StringConstraints(min_length=1, max_length=128)]
PasswordSetupString = Annotated[str, StringConstraints(min_length=8, max_length=128)]
ShortCodeString = Annotated[str, StringConstraints(min_length=1, max_length=32)]
MagicTokenString = Annotated[str, StringConstraints(min_length=8, max_length=512)]
TariffKeyString = Annotated[str, StringConstraints(min_length=1, max_length=128)]
OptionalTariffKeyString = Annotated[str, StringConstraints(max_length=128)]
SaleModeString = Annotated[str, StringConstraints(max_length=64)]
LongTextString = Annotated[str, StringConstraints(max_length=4096)]
PayerPhoneString = Annotated[str, StringConstraints(max_length=32)]
ChangeModeString = Annotated[str, StringConstraints(min_length=1, max_length=64)]
LanguageString = Annotated[str, StringConstraints(min_length=2, max_length=16)]
DeviceTokenString = Annotated[str, StringConstraints(min_length=8, max_length=128)]
DeviceNameTransportString = Annotated[str, StringConstraints(max_length=256)]
TicketSubjectString = Annotated[str, StringConstraints(min_length=1, max_length=160)]
# The transport cap, not the message cap: markup costs characters the reader
# never sees, so the real limit is applied to the visible text after
# sanitizing (``support_message_body``). This only stops absurd payloads.
TicketBodyString = Annotated[str, StringConstraints(max_length=32000)]
TicketBodyFormat = Literal["text", "html"]


class WebAppEmailPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    email: EmailStr

    @field_validator("email")
    @classmethod
    def _normalize_and_limit_email(cls, value: EmailStr) -> str:
        normalized = normalize_email(str(value))
        if len(normalized) > 254:
            raise ValueError("email_too_long")
        return cast(str, normalized)


class WebAppEmailCodePayload(WebAppEmailPayload):
    code: str = ""


class WebAppEmailRequestPayload(WebAppEmailPayload):
    language: str | None = None
    referral_code: str | None = None
    start_param: str | None = None


class WebAppEmailCodeAuthPayload(WebAppEmailCodePayload):
    referral_code: str | None = None
    start_param: str | None = None


class WebAppEmailPasswordPayload(WebAppEmailPayload):
    password: PasswordAuthString


class WebAppSetPasswordPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    password: PasswordSetupString
    password_confirm: PasswordSetupString
    code: ShortCodeString


class WebAppEmailMagicPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    token: MagicTokenString


class WebAppEmailMagicAuthPayload(WebAppEmailMagicPayload):
    referral_code: str | None = None
    start_param: str | None = None


class WebAppTelegramAuthPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    init_data: str = ""
    id_token: str = ""
    nonce: str = ""
    auth_data: Any = None
    referral_code: str | None = None
    start_param: str | None = None


class WebAppTelegramMergePayload(WebAppTelegramAuthPayload):
    email_code: ShortCodeString


class WebAppAccountMergePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email_code: ShortCodeString | None = None


class WebAppPasskeyCredentialPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    challenge: Annotated[str, StringConstraints(min_length=16, max_length=1024)]
    credential: dict[str, Any]
    name: Annotated[str, StringConstraints(max_length=80)] | None = None


class WebAppPasskeyDeletePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    credential_id: Annotated[str, StringConstraints(min_length=8, max_length=1024)]


class WebAppExternalIdentityPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    provider: Annotated[
        str, StringConstraints(min_length=1, max_length=64, pattern=r"^[a-z][a-z0-9_-]*$")
    ]


class WebAppEmailChangeCurrentPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    code: ShortCodeString


class WebAppEmailChangeNewPayload(WebAppEmailPayload):
    change_token: MagicTokenString


class WebAppEmailChangeConfirmPayload(WebAppEmailChangeNewPayload):
    code: ShortCodeString


class WebAppPromoApplyPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    code: ActivationCodeString
    confirmed_target: TariffKeyString | None = Field(default_factory=lambda: None)


class WebAppCheckoutAddonsPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_count: int | None = Field(default=None, ge=0)
    # Total resettable quota selected for each tariff accounting period.
    # These are not consumable top-up amounts.
    regular_limit_gb: float | None = Field(default=None, ge=0)
    premium_limit_gb: float | None = Field(default=None, ge=0)


class WebAppPaymentCreatePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    method: str = ""
    quote_token: Annotated[str, StringConstraints(max_length=4096)] | None = None
    gift: bool = False
    gift_recipient_email: EmailStr | None = None
    gift_show_sender: bool = Field(default=False, strict=True)
    payer_email: EmailStr | None = None
    payer_phone: PayerPhoneString | None = None
    months: Any = None
    duration_days: int | None = Field(default=None, strict=True, gt=0, le=2147483647)
    traffic_gb: Any = None
    device_count: Any = None
    tariff_key: OptionalTariffKeyString | None = None
    sale_mode: SaleModeString | None = None
    renew_hwid_devices: bool | None = None
    checkout_addons: WebAppCheckoutAddonsPayload | None = None
    balance_source: Literal["user", "partner"] | None = None
    balance_auto_renew: bool = Field(default=False, strict=True)
    use_partner_balance: bool = False
    promo_code: ActivationCodeString | None = None
    description: LongTextString | None = None
    comment: LongTextString | None = None
    note: LongTextString | None = None


class WebAppBalanceTopupPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    method: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    amount: float = Field(gt=0, allow_inf_nan=False, strict=True)


class WebAppPlansViewedPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    plans_count: int = 0
    tariff_key: OptionalTariffKeyString | None = None


class WebAppPromoQuotePayload(WebAppPaymentCreatePayload):
    auto_suggest: bool = False
    model_config = ConfigDict(extra="ignore")

    promo_code: ActivationCodeString


class WebAppSubscriptionQuotePayload(WebAppPaymentCreatePayload):
    model_config = ConfigDict(extra="ignore")


class WebAppBalanceRenewalSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: Literal["user", "partner"]
    tariff_key: TariffKeyString
    duration_days: int = Field(gt=0, strict=True)


class WebAppAutoRenewPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    enabled: bool
    creator_cancellation_confirmed: bool = False
    balance_renewal: WebAppBalanceRenewalSelection | None = None


class WebAppSubscriptionReissuePayload(BaseModel):
    """Empty body for the subscription reissue action (extra keys ignored)."""

    model_config = ConfigDict(extra="ignore")


class WebAppTariffChangePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    tariff_key: TariffKeyString
    mode: ChangeModeString


class WebAppLanguagePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    language: LanguageString


class WebAppDeviceDisconnectPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    token: DeviceTokenString


class WebAppDeviceRenamePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    token: DeviceTokenString
    # Transport cap only: the real limit applies to the normalized name.
    name: DeviceNameTransportString = ""


SupportCategory = Annotated[
    str, StringConstraints(min_length=1, max_length=129), AfterValidator(validate_support_category)
]
SupportPriority = Literal["low", "normal", "high", "urgent"]
SupportStatus = Literal["open", "awaiting_user", "awaiting_admin", "resolved", "closed"]


class CreateTicketPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    subject: TicketSubjectString
    category: SupportCategory = "other"
    priority: Literal["normal", "high"] = "normal"
    body: TicketBodyString
    body_format: TicketBodyFormat = "text"
    payment_id: int | None = Field(default=None, gt=0, le=2_147_483_647)
    help_article: str | None = Field(
        default_factory=lambda: None, max_length=MAX_DOCUMENT_SLUG_LENGTH
    )

    @field_validator("subject")
    @classmethod
    def _strip_required_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("empty_text")
        return stripped

    @field_validator("body")
    @classmethod
    def _strip_body(cls, value: str) -> str:
        return value.strip()


class TicketReplyPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    body: TicketBodyString
    body_format: TicketBodyFormat = "text"

    @field_validator("body")
    @classmethod
    def _strip_body(cls, value: str) -> str:
        return value.strip()


class AdminTicketReplyPayload(TicketReplyPayload):
    is_internal_note: bool = False


class AdminTicketPatchPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    status: SupportStatus | None = None
    priority: SupportPriority | None = None
    category: SupportCategory | None = None
    assigned_admin_id: int | None = None


# ``secrets.token_urlsafe(16)``: the shape of QR sign-in codes and request ids.
QrLoginTokenString = Annotated[
    str, StringConstraints(min_length=22, max_length=22, pattern=r"^[A-Za-z0-9_-]{22}$")
]


class WebAppQrLoginRequestPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    request_id: QrLoginTokenString


class WebAppQrLoginClaimPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    code: QrLoginTokenString


class WebAppQrLoginApprovePayload(WebAppQrLoginRequestPayload):
    number: int = Field(ge=0, le=99)
