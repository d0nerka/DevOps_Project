from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db
from app.models.client import Client
from app.models.user import User
from app.schemas.client import ClientCreate, ClientOut, ClientUpdate
from app.services import crm_service, csv_service

router = APIRouter(prefix="/api/clients", tags=["Clients"])


@router.get("", response_model=list[ClientOut])
def list_clients(
    search: str | None = Query(default=None),
    company: str | None = Query(default=None),
    sort_by: str = Query(default="created_at"),
    order: str = Query(default="desc"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Client]:
    """List clients visible to the current user with filtering and sorting."""
    return crm_service.list_clients(
        db, current_user, search=search, company=company, sort_by=sort_by, order=order
    )


@router.post("", response_model=ClientOut, status_code=status.HTTP_201_CREATED)
def create_client(
    payload: ClientCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Client:
    """Create a new client."""
    return crm_service.create_client(db, current_user, payload)


@router.get("/export")
def export_clients_csv(
    search: str | None = Query(default=None),
    company: str | None = Query(default=None),
    sort_by: str = Query(default="created_at"),
    order: str = Query(default="desc"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Export clients to CSV with UTF-8 BOM."""
    clients = crm_service.list_clients(
        db, current_user, search=search, company=company, sort_by=sort_by, order=order
    )
    headers = ["ID", "Имя", "Фамилия", "Email", "Телефон", "Компания", "Создан"]
    rows = [
        [
            c.id,
            c.first_name,
            c.last_name,
            c.email,
            c.phone or "",
            c.company or "",
            c.created_at.strftime("%Y-%m-%d %H:%M:%S") if c.created_at else "",
        ]
        for c in clients
    ]
    buf = csv_service.generate_csv_stream(headers, rows)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="clients.csv"'},
    )


@router.get("/{client_id}", response_model=ClientOut)
def get_client(
    client_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Client:
    """Get a specific client by ID."""
    return crm_service.get_client(db, current_user, client_id)


@router.put("/{client_id}", response_model=ClientOut)
def update_client(
    client_id: int,
    payload: ClientUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Client:
    """Update a client by ID."""
    return crm_service.update_client(db, current_user, client_id, payload)


@router.delete("/{client_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_client(
    client_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete a client by ID."""
    crm_service.delete_client(db, current_user, client_id)
