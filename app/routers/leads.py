from fastapi import APIRouter, BackgroundTasks, Body, Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db
from app.models.client import Client
from app.models.deal import Deal
from app.models.lead import Lead, LeadStatus
from app.models.user import User
from app.schemas.deal import DealOut
from app.schemas.lead import LeadConvertRequest, LeadCreate, LeadOut, LeadUpdate
from app.services import crm_service, csv_service, telegram_service

router = APIRouter(prefix="/api/leads", tags=["Leads"])


@router.get("", response_model=list[LeadOut])
def list_leads(
    search: str | None = Query(default=None),
    status_filter: LeadStatus | None = Query(default=None, alias="status"),
    tag: str | None = Query(default=None),
    client_id: int | None = Query(default=None),
    sort_by: str = Query(default="created_at"),
    order: str = Query(default="desc"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Lead]:
    """List leads visible to the current user with filtering and sorting."""
    return crm_service.list_leads(
        db,
        current_user,
        search=search,
        status_filter=status_filter.value if status_filter else None,
        tag=tag,
        client_id=client_id,
        sort_by=sort_by,
        order=order,
    )


@router.post("", response_model=LeadOut, status_code=status.HTTP_201_CREATED)
def create_lead(
    payload: LeadCreate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Lead:
    """Create a new lead and dispatch rich Telegram notification with inline action buttons."""
    lead = crm_service.create_lead(db, current_user, payload)
    client = db.get(Client, lead.client_id)
    client_name = f"{client.first_name} {client.last_name}" if client else "Клиент"
    client_phone = client.phone if client else None

    background_tasks.add_task(
        telegram_service.notify_new_lead,
        lead_title=lead.title,
        client_name=client_name,
        source=lead.source,
        owner_name=current_user.full_name,
        client_phone=client_phone,
        tags=lead.tags,
        lead_id=lead.id,
    )
    return lead


@router.get("/export")
def export_leads_csv(
    search: str | None = Query(default=None),
    status_filter: LeadStatus | None = Query(default=None, alias="status"),
    tag: str | None = Query(default=None),
    client_id: int | None = Query(default=None),
    sort_by: str = Query(default="created_at"),
    order: str = Query(default="desc"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Export leads to CSV with UTF-8 BOM."""
    leads = crm_service.list_leads(
        db,
        current_user,
        search=search,
        status_filter=status_filter.value if status_filter else None,
        tag=tag,
        client_id=client_id,
        sort_by=sort_by,
        order=order,
    )
    headers = ["ID", "Название", "ID Клиента", "Статус", "Источник", "Создан"]
    rows = [
        [
            lead.id,
            lead.title,
            lead.client_id,
            lead.status,
            lead.source or "",
            lead.created_at.strftime("%Y-%m-%d %H:%M:%S") if lead.created_at else "",
        ]
        for lead in leads
    ]
    buf = csv_service.generate_csv_stream(headers, rows)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="leads.csv"'},
    )


@router.get("/{lead_id}", response_model=LeadOut)
def get_lead(
    lead_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Lead:
    """Get a specific lead by ID."""
    return crm_service.get_lead(db, current_user, lead_id)


@router.put("/{lead_id}", response_model=LeadOut)
@router.patch("/{lead_id}", response_model=LeadOut)
def update_lead(
    lead_id: int,
    payload: LeadUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Lead:
    """Update a lead by ID with stage validation."""
    return crm_service.update_lead(db, current_user, lead_id, payload)


@router.post("/{lead_id}/convert", response_model=DealOut, status_code=status.HTTP_201_CREATED)
def convert_lead(
    lead_id: int,
    payload: LeadConvertRequest | None = Body(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Deal:
    """Convert a lead into a deal atomically with tag and comment carryover."""
    return crm_service.convert_lead_to_deal(
        db,
        current_user,
        lead_id,
        payload or LeadConvertRequest(),
    )


@router.delete("/{lead_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lead(
    lead_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete a lead by ID."""
    crm_service.delete_lead(db, current_user, lead_id)
