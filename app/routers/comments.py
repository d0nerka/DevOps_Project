from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.comment import CommentCreate, CommentOut
from app.services import crm_service

router = APIRouter(prefix="/api", tags=["Comments"])


@router.get("/{entity_type}/{entity_id}/comments", response_model=list[CommentOut])
def list_comments(
    entity_type: str,
    entity_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    """Retrieve all comments for a client, lead, or deal."""
    return crm_service.list_comments(db, current_user, entity_type, entity_id)


@router.post(
    "/{entity_type}/{entity_id}/comments",
    response_model=CommentOut,
    status_code=status.HTTP_201_CREATED,
)
def create_comment(
    entity_type: str,
    entity_id: int,
    payload: CommentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Post a new manager comment or note on a client, lead, or deal."""
    return crm_service.create_comment(db, current_user, entity_type, entity_id, payload.text)
