from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CommentCreate(BaseModel):
    """Schema for adding a comment to an entity."""

    text: str = Field(min_length=1, max_length=2000)


class CommentOut(BaseModel):
    """Schema for returning comment information."""

    id: int
    user_id: int
    entity_type: str
    entity_id: int
    text: str
    created_at: datetime
    user_full_name: str | None = None
    user_role: str | None = None

    model_config = ConfigDict(from_attributes=True)
