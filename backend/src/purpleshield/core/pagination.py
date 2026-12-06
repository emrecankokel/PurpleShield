"""Opaque cursor pagination over ``(created_at, id)`` ordered lists."""

import base64
import binascii
import uuid
from datetime import datetime

from pydantic import BaseModel

from purpleshield.core.errors import ValidationFailed

DEFAULT_LIMIT = 50
MAX_LIMIT = 200


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None


def encode_cursor(timestamp: datetime, item_id: uuid.UUID) -> str:
    raw = f"{timestamp.isoformat()}|{item_id}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        timestamp, item_id = base64.urlsafe_b64decode(padded).decode().split("|", 1)
        return datetime.fromisoformat(timestamp), uuid.UUID(item_id)
    except (ValueError, binascii.Error, UnicodeDecodeError) as exc:
        raise ValidationFailed("The cursor is not valid.", error_code="INVALID_CURSOR") from exc
