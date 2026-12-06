import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from purpleshield.core.models import Base, created_at_column, text_enum, uuid_pk


class AssetKind(StrEnum):
    WEB = "web"
    HOST = "host"


class ScopeStatus(StrEnum):
    """Stored state. "expired" is derived from ``expires_at`` and never stored."""

    PENDING = "pending"
    APPROVED = "approved"
    REVOKED = "revoked"


class Asset(Base):
    __tablename__ = "assets"
    __table_args__ = {"schema": "core"}

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(128), unique=True)
    # Stable identifier inside the lab, e.g. the compose service name.
    lab_identifier: Mapped[str] = mapped_column(String(128), unique=True)
    kind: Mapped[AssetKind] = mapped_column(text_enum(AssetKind, "asset_kind"))
    address: Mapped[str] = mapped_column(String(512))
    description: Mapped[str | None] = mapped_column(Text)
    scope_status: Mapped[ScopeStatus] = mapped_column(
        text_enum(ScopeStatus, "scope_status"), default=ScopeStatus.PENDING
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    def is_in_scope(self, now: datetime) -> bool:
        """Work may target this asset only while approved and not expired."""
        return (
            self.scope_status is ScopeStatus.APPROVED
            and self.expires_at is not None
            and self.expires_at > now
        )

    def effective_status(self, now: datetime) -> str:
        if self.scope_status is ScopeStatus.APPROVED and not self.is_in_scope(now):
            return "expired"
        return self.scope_status.value
