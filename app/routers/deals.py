from fastapi import APIRouter, BackgroundTasks, Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db
from app.models.deal import Deal, DealStatus
from app.models.user import User
from app.schemas.deal import DealCreate, DealOut, DealUpdate
from app.services import crm_service, csv_service

router = APIRouter(prefix="/api/deals", tags=["Deals"])


@router.get("", response_model=list[DealOut])
def list_deals(
    search: str | None = Query(default=None),
    status_filter: DealStatus | None = Query(default=None, alias="status"),
    tag: str | None = Query(default=None),
    client_id: int | None = Query(default=None),
    sort_by: str = Query(default="created_at"),
    order: str = Query(default="desc"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[Deal]:
    """List deals visible to the current user with filtering and sorting."""
    return crm_service.list_deals(
        db,
        current_user,
        search=search,
        status_filter=status_filter.value if status_filter else None,
        tag=tag,
        client_id=client_id,
        sort_by=sort_by,
        order=order,
    )


@router.post("", response_model=DealOut, status_code=status.HTTP_201_CREATED)
def create_deal(
    payload: DealCreate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Deal:
    """Create a new deal and execute automation rules if started non-New."""
    return crm_service.create_deal(db, current_user, payload, background_tasks=background_tasks)


@router.get("/export")
def export_deals_csv(
    search: str | None = Query(default=None),
    status_filter: DealStatus | None = Query(default=None, alias="status"),
    tag: str | None = Query(default=None),
    client_id: int | None = Query(default=None),
    sort_by: str = Query(default="created_at"),
    order: str = Query(default="desc"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Export deals to CSV with UTF-8 BOM."""
    deals = crm_service.list_deals(
        db,
        current_user,
        search=search,
        status_filter=status_filter.value if status_filter else None,
        tag=tag,
        client_id=client_id,
        sort_by=sort_by,
        order=order,
    )
    headers = ["ID", "Название", "ID Клиента", "Сумма", "Статус", "Создан"]
    rows = [
        [
            d.id,
            d.title,
            d.client_id,
            f"{d.amount:.2f}",
            d.status,
            d.created_at.strftime("%Y-%m-%d %H:%M:%S") if d.created_at else "",
        ]
        for d in deals
    ]
    buf = csv_service.generate_csv_stream(headers, rows)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="deals.csv"'},
    )


@router.get("/{deal_id}", response_model=DealOut)
def get_deal(
    deal_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Deal:
    """Get a specific deal by ID."""
    return crm_service.get_deal(db, current_user, deal_id)


@router.put("/{deal_id}", response_model=DealOut)
@router.patch("/{deal_id}", response_model=DealOut)
def update_deal(
    deal_id: int,
    payload: DealUpdate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Deal:
    """Update a deal by ID, validate stage rules, and execute automation rules."""
    return crm_service.update_deal(
        db, current_user, deal_id, payload, background_tasks=background_tasks
    )


@router.delete("/{deal_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_deal(
    deal_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete a deal by ID."""
    crm_service.delete_deal(db, current_user, deal_id)
