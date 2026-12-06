import ipaddress
import re
import uuid
from datetime import datetime
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, model_validator

from purpleshield.modules.assets.models import Asset, AssetKind

_LABEL = r"[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
_HOSTNAME = re.compile(rf"^(?=.{{1,253}}$){_LABEL}(\.{_LABEL})*$")
_IDENTIFIER = r"^[a-z0-9][a-z0-9._-]{1,127}$"


def _valid_host(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return bool(_HOSTNAME.match(host))
    return True


class AssetCreate(BaseModel):
    name: str = Field(min_length=2, max_length=128)
    lab_identifier: str = Field(pattern=_IDENTIFIER)
    kind: AssetKind
    address: str = Field(min_length=1, max_length=512)
    description: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _check_address(self) -> Self:
        # Syntax only. Whether the address really is inside the lab network is
        # enforced when work runs (SSRF guard, Phase 4) and attested by the
        # admin who approves the scope.
        if self.kind is AssetKind.WEB:
            parts = urlsplit(self.address)
            if parts.scheme not in {"http", "https"} or not parts.hostname:
                raise ValueError("A web asset needs an http(s) URL.")
            if parts.username or parts.password:
                raise ValueError("Credentials must not be embedded in the URL.")
            if not _valid_host(parts.hostname):
                raise ValueError("The URL host is not a valid hostname or IP address.")
        elif not _valid_host(self.address):
            raise ValueError("A host asset needs a hostname or IP address.")
        return self


class ScopeDecision(BaseModel):
    decision: Literal["approve", "revoke"]
    expires_at: datetime | None = Field(
        default=None, description="Required to approve; must be in the future."
    )
    note: str | None = Field(default=None, max_length=500)


class AssetOut(BaseModel):
    id: uuid.UUID
    name: str
    lab_identifier: str
    kind: AssetKind
    address: str
    description: str | None
    scope_status: Literal["pending", "approved", "revoked", "expired"]
    in_scope: bool
    approved_by: uuid.UUID | None
    approved_at: datetime | None
    expires_at: datetime | None
    created_by: uuid.UUID | None
    created_at: datetime

    @classmethod
    def from_asset(cls, asset: Asset, now: datetime) -> "AssetOut":
        return cls(
            id=asset.id,
            name=asset.name,
            lab_identifier=asset.lab_identifier,
            kind=asset.kind,
            address=asset.address,
            description=asset.description,
            scope_status=asset.effective_status(now),
            in_scope=asset.is_in_scope(now),
            approved_by=asset.approved_by,
            approved_at=asset.approved_at,
            expires_at=asset.expires_at,
            created_by=asset.created_by,
            created_at=asset.created_at,
        )
