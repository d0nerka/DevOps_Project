from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class TaskBase(BaseModel):
    """Base fields for Task schemas."""

    title: str = Field(..., min_length=1, max_length=255)
    due_date: date | None = None
    client_id: int | None = None
    deal_id: int | None = None


class TaskCreate(TaskBase):
    """Payload for creating a new Task."""


class TaskUpdate(BaseModel):
    """Payload for updating an existing Task."""

    title: str | None = Field(default=None, min_length=1, max_length=255)
    due_date: date | None = None
    is_done: bool | None = None
    client_id: int | None = None
    deal_id: int | None = None


class TaskOut(TaskBase):
    """Output representation of a Task."""

    id: int
    owner_id: int
    is_done: bool
    created_at: datetime
    updated_at: datetime
    client_name: str | None = None
    deal_title: str | None = None

    model_config = ConfigDict(from_attributes=True)
