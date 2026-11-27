from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.lead import LeadStatus


class LeadConvertRequest(BaseModel):
    """Optional payload for converting a lead into a deal."""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    amount: Decimal = Field(default=Decimal("0.00"), ge=0)


class LeadCreate(BaseModel):
    """Schema for creating a new lead."""

    client_id: int
    title: str = Field(min_length=1, max_length=200)
    status: LeadStatus = LeadStatus.NEW
    source: str | None = Field(default=None, max_length=100)
    notes: str | None = None
    tags: list[str] = Field(default_factory=list)
    reject_reason: str | None = Field(default=None, max_length=255)


class LeadUpdate(BaseModel):
    """Schema for updating an existing lead."""

    client_id: int | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    status: LeadStatus | None = None
    source: str | None = Field(default=None, max_length=100)
    notes: str | None = None
    tags: list[str] | None = None
    reject_reason: str | None = Field(default=None, max_length=255)


class LeadOut(BaseModel):
    """Lead response schema."""

    id: int
    owner_id: int
    client_id: int
    title: str
    status: str
    source: str | None
    notes: str | None
    tags: list[str] = Field(default_factory=list)
    reject_reason: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
