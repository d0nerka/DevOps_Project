from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.deal import DealStatus


class DealCreate(BaseModel):
    """Schema for creating a new deal."""

    client_id: int
    lead_id: int | None = None
    title: str = Field(min_length=1, max_length=200)
    amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    status: DealStatus = DealStatus.NEW
    notes: str | None = None
    tags: list[str] = Field(default_factory=list)
    reject_reason: str | None = Field(default=None, max_length=255)


class DealUpdate(BaseModel):
    """Schema for updating an existing deal."""

    client_id: int | None = None
    lead_id: int | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    amount: Decimal | None = Field(default=None, ge=0)
    status: DealStatus | None = None
    notes: str | None = None
    tags: list[str] | None = None
    reject_reason: str | None = Field(default=None, max_length=255)


class DealOut(BaseModel):
    """Deal response schema."""

    id: int
    owner_id: int
    client_id: int
    lead_id: int | None
    title: str
    amount: Decimal
    status: str
    notes: str | None
    tags: list[str] = Field(default_factory=list)
    reject_reason: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
