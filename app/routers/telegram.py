from datetime import date
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.deps import get_current_user
from app.database import get_db
from app.models.task import Task
from app.models.user import User
from app.services import telegram_handler, telegram_service

router = APIRouter(prefix="/api", tags=["Telegram"])


@router.post("/webhooks/telegram")
async def telegram_webhook(
    update: dict[str, Any],
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Process incoming Telegram Bot updates (commands and callback queries)."""
    return await telegram_handler.process_telegram_update(update, db)


@router.post("/telegram/notify-overdue")
def notify_overdue_tasks_endpoint(
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Send summary of overdue uncompleted tasks to Telegram."""
    today = date.today()
    stmt = (
        select(Task)
        .options(joinedload(Task.client))
        .where(
            Task.is_done.is_(False),
            Task.due_date.is_not(None),
            Task.due_date < today,
        )
        .order_by(Task.due_date.asc())
    )
    if current_user.role != "admin":
        stmt = stmt.where(Task.owner_id == current_user.id)

    tasks = db.scalars(stmt).unique().all()
    tasks_data = [
        {
            "id": t.id,
            "title": t.title,
            "due_date": t.due_date.isoformat() if t.due_date else None,
            "client_name": t.client_name,
        }
        for t in tasks
    ]

    target_chat = current_user.telegram_chat_id
    background_tasks.add_task(
        telegram_service.notify_overdue_tasks,
        tasks_data=tasks_data,
        chat_id=target_chat,
    )
    return {"status": "ok", "count": len(tasks_data)}
