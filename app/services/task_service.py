from datetime import date

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.client import Client
from app.models.deal import Deal
from app.models.task import Task
from app.models.user import User, UserRole
from app.schemas.task import TaskCreate, TaskUpdate


def list_tasks(
    db: Session,
    current_user: User,
    filter_mode: str | None = None,
    is_done: bool | None = None,
    client_id: int | None = None,
    deal_id: int | None = None,
) -> list[Task]:
    """Retrieve tasks with RBAC and optional filtering."""
    stmt = (
        select(Task)
        .options(joinedload(Task.client), joinedload(Task.deal))
        .order_by(Task.is_done.asc(), Task.due_date.asc().nulls_last(), Task.created_at.desc())
    )

    if current_user.role != UserRole.ADMIN.value:
        stmt = stmt.where(Task.owner_id == current_user.id)

    today = date.today()
    if filter_mode == "today":
        stmt = stmt.where(Task.due_date == today)
    elif filter_mode == "overdue":
        stmt = stmt.where(Task.due_date < today, Task.is_done.is_(False))
    elif filter_mode == "upcoming":
        stmt = stmt.where(Task.due_date >= today)

    if is_done is not None:
        stmt = stmt.where(Task.is_done.is_(is_done))

    if client_id is not None:
        stmt = stmt.where(Task.client_id == client_id)

    if deal_id is not None:
        stmt = stmt.where(Task.deal_id == deal_id)

    return list(db.scalars(stmt).unique().all())


def get_task(db: Session, current_user: User, task_id: int) -> Task:
    """Retrieve a single task ensuring RBAC access."""
    stmt = (
        select(Task)
        .options(joinedload(Task.client), joinedload(Task.deal))
        .where(Task.id == task_id)
    )
    task = db.scalar(stmt)
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found",
        )
    if current_user.role != UserRole.ADMIN.value and task.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions to access this task",
        )
    return task


def create_task(db: Session, current_user: User, payload: TaskCreate) -> Task:
    """Create a new task owned by the current user."""
    if payload.client_id:
        client = db.get(Client, payload.client_id)
        if not client:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Linked client not found",
            )
        if current_user.role != UserRole.ADMIN.value and client.owner_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot link task to another user's client",
            )

    if payload.deal_id:
        deal = db.get(Deal, payload.deal_id)
        if not deal:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Linked deal not found",
            )
        if current_user.role != UserRole.ADMIN.value and deal.owner_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot link task to another user's deal",
            )

    task = Task(
        owner_id=current_user.id,
        title=payload.title,
        due_date=payload.due_date,
        client_id=payload.client_id,
        deal_id=payload.deal_id,
        is_done=False,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return get_task(db, current_user, task.id)


def update_task(
    db: Session,
    current_user: User,
    task_id: int,
    payload: TaskUpdate,
) -> Task:
    """Update task fields."""
    task = get_task(db, current_user, task_id)
    update_data = payload.model_dump(exclude_unset=True)

    for field, val in update_data.items():
        setattr(task, field, val)

    db.commit()
    db.refresh(task)
    return get_task(db, current_user, task.id)


def toggle_task(db: Session, current_user: User, task_id: int) -> Task:
    """Toggle completion status of a task."""
    task = get_task(db, current_user, task_id)
    task.is_done = not task.is_done
    db.commit()
    db.refresh(task)
    return get_task(db, current_user, task.id)


def delete_task(db: Session, current_user: User, task_id: int) -> None:
    """Delete a task."""
    task = get_task(db, current_user, task_id)
    db.delete(task)
    db.commit()
