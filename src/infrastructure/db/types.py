from datetime import UTC, datetime
from typing import Annotated

from sqlalchemy import DateTime, String
from sqlalchemy.orm import mapped_column

Str32 = Annotated[str, 32]
Str64 = Annotated[str, 64]
Str256 = Annotated[str, 256]
CreatedAt = Annotated[
    datetime,
    mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    ),
]

TYPE_ANNOTATION_MAP = {
    Str32: String(32),
    Str64: String(64),
    Str256: String(256),
}
