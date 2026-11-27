from datetime import date, timedelta

from fastapi import BackgroundTasks
from sqlalchemy.orm import Session

from app.models.activity_log import ActivityLog
from app.models.client import Client
from app.models.deal import Deal, DealStatus
from app.models.task import Task
from app.models.user import User
from app.services import telegram_service


def handle_deal_status_automation(
    db: Session,
    deal: Deal,
    old_status: str,
    new_status: str,
    current_user: User,
    background_tasks: BackgroundTasks | None = None,
) -> None:
    """Execute Bitrix24-style automation rules when a deal status changes."""
    if old_status == new_status:
        return

    client = db.get(Client, deal.client_id)
    client_name = f"{client.first_name} {client.last_name}" if client else "Клиент"

    # 1. Transition to In Progress: Create task (+1 day) & notify TG
    if new_status == DealStatus.IN_PROGRESS.value:
        task_due = date.today() + timedelta(days=1)
        task_title = f"Связаться по договору: {deal.title}"
        task = Task(
            owner_id=deal.owner_id,
            client_id=deal.client_id,
            deal_id=deal.id,
            title=task_title,
            due_date=task_due,
            is_done=False,
        )
        db.add(task)

        # Log automation event
        log = ActivityLog(
            user_id=current_user.id,
            entity_type="deal",
            entity_id=deal.id,
            action="automation_triggered",
            old_value=old_status,
            new_value=f"Авто-задача: {task_title}",
        )
        db.add(log)

        if background_tasks:
            background_tasks.add_task(
                telegram_service.notify_deal_in_progress,
                deal_title=deal.title,
                client_name=client_name,
                owner_name=current_user.full_name,
            )

    # 2. Transition to Won: Create task (today) & notify TG congratulation
    elif new_status == DealStatus.WON.value:
        task_due = date.today()
        task_title = f"Выставить счёт и закрывающие документы: {deal.title}"
        task = Task(
            owner_id=deal.owner_id,
            client_id=deal.client_id,
            deal_id=deal.id,
            title=task_title,
            due_date=task_due,
            is_done=False,
        )
        db.add(task)

        log = ActivityLog(
            user_id=current_user.id,
            entity_type="deal",
            entity_id=deal.id,
            action="automation_triggered",
            old_value=old_status,
            new_value=f"Авто-задача: {task_title}",
        )
        db.add(log)

        if background_tasks:
            background_tasks.add_task(
                telegram_service.notify_deal_won,
                deal_title=deal.title,
                amount_str=f"{deal.amount:.2f}",
                client_name=client_name,
                owner_name=current_user.full_name,
            )

    # 3. Transition to Lost: notify TG with reject reason
    elif new_status == DealStatus.LOST.value:
        log = ActivityLog(
            user_id=current_user.id,
            entity_type="deal",
            entity_id=deal.id,
            action="automation_triggered",
            old_value=old_status,
            new_value=f"Проигрыш: {deal.reject_reason}",
        )
        db.add(log)

        if background_tasks:
            background_tasks.add_task(
                telegram_service.notify_deal_lost,
                deal_title=deal.title,
                reject_reason=deal.reject_reason or "Не указана",
                client_name=client_name,
                owner_name=current_user.full_name,
            )
