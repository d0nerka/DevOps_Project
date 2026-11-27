from typing import Literal

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db
from app.models.activity_log import ActivityLog
from app.models.user import User
from app.schemas.activity_log import ActivityLogOut
from app.services import crm_service

router = APIRouter(prefix="/api", tags=["History"])


@router.get("/{entity_type}/{entity_id}/history", response_model=list[ActivityLogOut])
@router.get("/history/{entity_type}/{entity_id}", response_model=list[ActivityLogOut])
def read_entity_history(
    entity_type: Literal["client", "lead", "deal"],
    entity_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ActivityLog]:
    """Return chronological audit history for a client, lead, or deal."""
    return crm_service.get_entity_history(db, current_user, entity_type, entity_id)
