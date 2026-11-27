from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ActivityLogOut(BaseModel):
    """Serialized audit log event."""

    id: int
    user_id: int
    entity_type: str
    entity_id: int
    action: str
    old_value: str | None
    new_value: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
