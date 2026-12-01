from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import ForeignKey, ForeignKeyConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class IdempotencyKey(Base):
    """A finished lab write, kept so a retried request gets the same answer."""

    __tablename__ = "idempotency_keys"
    __table_args__ = (ForeignKeyConstraint(["lab_id", "user_id"], ["users.lab_id", "users.id"]),)

    lab_id: Mapped[UUID] = mapped_column(ForeignKey("labs.id"), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(primary_key=True)
    request_hash: Mapped[str]
    response_status: Mapped[int]
    response_body: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
