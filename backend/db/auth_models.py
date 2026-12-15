"""External login, WebAuthn and QR sign-in persistence models."""

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from db.base import Base


class UserExternalIdentity(Base):
    """Stable identity received from an external OAuth/OIDC provider."""

    __tablename__ = "user_external_identities"
    __table_args__ = (
        UniqueConstraint("provider", "subject", name="uq_external_identity_provider_subject"),
        UniqueConstraint("user_id", "provider", name="uq_external_identity_user_provider"),
    )

    identity_id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.user_id"), nullable=False, index=True)
    provider = Column(String(32), nullable=False, index=True)
    subject = Column(String(255), nullable=False)
    email = Column(String(254), nullable=True)
    email_verified = Column(Boolean, nullable=False, default=False)
    display_name = Column(String(255), nullable=True)
    picture_url = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    last_used_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User")


class AccountRole(Base):
    """Current role assignment; the event table keeps its full history."""

    __tablename__ = "account_roles"

    user_id = Column(BigInteger, ForeignKey("users.user_id"), primary_key=True)
    role = Column(String(16), primary_key=True)
    granted_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    granted_by = Column(BigInteger, ForeignKey("users.user_id"), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    revoked_by = Column(BigInteger, ForeignKey("users.user_id"), nullable=True)


class AccountRoleEvent(Base):
    __tablename__ = "account_role_events"

    event_id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.user_id"), nullable=False)
    role = Column(String(16), nullable=False)
    action = Column(String(16), nullable=False)
    actor_user_id = Column(BigInteger, ForeignKey("users.user_id"), nullable=True)
    source = Column(String(32), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class AccountAlias(Base):
    """Resolve historical numeric references without reviving old sessions."""

    __tablename__ = "account_aliases"

    old_user_id = Column(BigInteger, primary_key=True)
    new_user_id = Column(BigInteger, ForeignKey("users.user_id"), nullable=False)
    reason = Column(String(64), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class UserEmailAddress(Base):
    """A verified address attached to an account independently of its login provider."""

    __tablename__ = "user_email_addresses"
    __table_args__ = (
        UniqueConstraint("email", name="uq_user_email_address_email"),
        Index(
            "uq_user_email_addresses_primary",
            "user_id",
            unique=True,
            postgresql_where=text("is_primary"),
            sqlite_where=text("is_primary = 1"),
        ),
        Index(
            "uq_user_email_addresses_notification",
            "user_id",
            unique=True,
            postgresql_where=text("is_notification"),
            sqlite_where=text("is_notification = 1"),
        ),
    )

    email_address_id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.user_id"), nullable=False, index=True)
    email = Column(String(254), nullable=False)
    source = Column(String(32), nullable=False, default="email")
    verified_at = Column(DateTime(timezone=True), nullable=False)
    is_primary = Column(Boolean, nullable=False, default=False)
    is_notification = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    user = relationship("User")


class UserPasskeyCredential(Base):
    """A WebAuthn public-key credential."""

    __tablename__ = "user_passkey_credentials"

    credential_pk = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.user_id"), nullable=False, index=True)
    credential_id = Column(String(1024), nullable=False, unique=True, index=True)
    public_key = Column(LargeBinary, nullable=False)
    sign_count = Column(BigInteger, nullable=False, default=0)
    transports = Column(String(255), nullable=True)
    device_type = Column(String(32), nullable=True)
    backed_up = Column(Boolean, nullable=False, default=False)
    name = Column(String(80), nullable=False, default="Passkey")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    last_used_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User")


class WebAuthnChallenge(Base):
    """Single-use WebAuthn challenge stored as a digest to prevent replay."""

    __tablename__ = "webauthn_challenges"

    challenge_hash = Column(String(64), primary_key=True)
    user_id = Column(BigInteger, ForeignKey("users.user_id"), nullable=True, index=True)
    ceremony = Column(String(16), nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    consumed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class QrLoginRequest(Base):
    """A browser waiting to be signed in from a device that already holds a session.

    The QR code shown by the browser carries a one-time code stored here only as a
    digest. A signed-in session claims the code, then confirms it by typing the
    two-digit number the waiting browser displays; the browser that started the
    request is the only one that can collect the resulting session.
    """

    __tablename__ = "qr_login_requests"

    request_id = Column(String(32), primary_key=True)
    code_hash = Column(String(64), nullable=False, unique=True)
    status = Column(String(16), nullable=False, default="pending")
    match_number = Column(Integer, nullable=False)
    number_attempts = Column(Integer, nullable=False, default=0)
    user_id = Column(BigInteger, ForeignKey("users.user_id"), nullable=True, index=True)
    requester_ip = Column(String(64), nullable=True)
    requester_user_agent = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    claimed_at = Column(DateTime(timezone=True), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)


class AdminApiToken(Base):
    """A scoped bearer credential an administrator issues to an agent.

    Only the SHA-256 digest of the secret is stored; the secret itself is shown
    once at creation. ``scopes`` holds the normalized scope strings described in
    ``bot.services.admin_api_tokens``.
    """

    __tablename__ = "admin_api_tokens"

    token_id = Column(Integer, primary_key=True, autoincrement=True)
    owner_user_id = Column(
        BigInteger,
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = Column(String(64), nullable=False)
    token_hash = Column(String(64), nullable=False, unique=True)
    token_hint = Column(String(8), nullable=False)
    scopes = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    last_used_ip = Column(String(64), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    revoked_by = Column(
        BigInteger,
        ForeignKey("users.user_id", ondelete="SET NULL"),
        nullable=True,
    )
