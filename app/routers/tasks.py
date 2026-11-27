from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db
from app.models.task import Task
from app.models.user import User
from app.schemas.task import TaskCreate, TaskOut, TaskUpdate
from app.services import csv_service, task_service

router = APIRouter(prefix="/api/tasks", tags=["Tasks"])


@router.get("", response_model=list[TaskOut])
def list_tasks(
    filter_mode: str | None = Query(default=None, alias="filter"),
    is_done: bool | None = Query(default=None),
    client_id: int | None = Query(default=None),
    deal_id: int | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Task]:
    """List tasks visible to the current user."""
    return task_service.list_tasks(
        db,
        current_user,
        filter_mode=filter_mode,
        is_done=is_done,
        client_id=client_id,
        deal_id=deal_id,
    )


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def create_task(
    payload: TaskCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Task:
    """Create a new follow-up task."""
    return task_service.create_task(db, current_user, payload)


@router.get("/export")
def export_tasks_csv(
    filter_mode: str | None = Query(default=None, alias="filter"),
    is_done: bool | None = Query(default=None),
    client_id: int | None = Query(default=None),
    deal_id: int | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Export tasks to CSV with UTF-8 BOM."""
    tasks = task_service.list_tasks(
        db,
        current_user,
        filter_mode=filter_mode,
        is_done=is_done,
        client_id=client_id,
        deal_id=deal_id,
    )
    headers = ["ID", "Заголовок", "Срок", "Выполнено", "Клиент", "Сделка", "Создано"]
    rows = [
        [
            t.id,
            t.title,
            t.due_date.isoformat() if t.due_date else "",
            "Да" if t.is_done else "Нет",
            t.client_name or "",
            t.deal_title or "",
            t.created_at.strftime("%Y-%m-%d %H:%M:%S") if t.created_at else "",
        ]
        for t in tasks
    ]
    buf = csv_service.generate_csv_stream(headers, rows)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="tasks.csv"'},
    )


@router.get("/{task_id}", response_model=TaskOut)
def get_task(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Task:
    """Get a task by ID."""
    return task_service.get_task(db, current_user, task_id)


@router.put("/{task_id}", response_model=TaskOut)
def update_task(
    task_id: int,
    payload: TaskUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Task:
    """Update task details."""
    return task_service.update_task(db, current_user, task_id, payload)


@router.patch("/{task_id}/toggle", response_model=TaskOut)
def toggle_task(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Task:
    """Toggle completion status of a task."""
    return task_service.toggle_task(db, current_user, task_id)


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(
    task_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Delete a task."""
    task_service.delete_task(db, current_user, task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
