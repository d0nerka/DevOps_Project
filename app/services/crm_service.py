from decimal import Decimal
from typing import Any

from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy import String, cast, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.activity_log import ActivityLog
from app.models.client import Client
from app.models.comment import Comment
from app.models.deal import Deal, DealStatus
from app.models.lead import Lead, LeadStatus
from app.models.user import User, UserRole
from app.schemas.client import ClientCreate, ClientUpdate
from app.schemas.deal import DealCreate, DealUpdate
from app.schemas.lead import LeadConvertRequest, LeadCreate, LeadUpdate
from app.services import automation


def _is_admin(user: User) -> bool:
    return user.role == UserRole.ADMIN.value


def _record_activity(
    db: Session,
    *,
    user_id: int,
    entity_type: str,
    entity_id: int,
    action: str,
    old_value: str | None = None,
    new_value: str | None = None,
) -> ActivityLog:
    log = ActivityLog(
        user_id=user_id,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        old_value=old_value,
        new_value=new_value,
    )
    db.add(log)
    return log


def _get_accessible_client(db: Session, user: User, client_id: int) -> Client:
    stmt = select(Client).where(Client.id == client_id)
    if not _is_admin(user):
        stmt = stmt.where(Client.owner_id == user.id)
    client = db.scalar(stmt)
    if client is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found")
    return client


def _get_accessible_lead(db: Session, user: User, lead_id: int) -> Lead:
    stmt = select(Lead).where(Lead.id == lead_id)
    if not _is_admin(user):
        stmt = stmt.where(Lead.owner_id == user.id)
    lead = db.scalar(stmt)
    if lead is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found")
    return lead


def _get_accessible_deal(db: Session, user: User, deal_id: int) -> Deal:
    stmt = select(Deal).where(Deal.id == deal_id)
    if not _is_admin(user):
        stmt = stmt.where(Deal.owner_id == user.id)
    deal = db.scalar(stmt)
    if deal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Deal not found")
    return deal


def _validate_deal_stage(
    deal_status: str,
    amount: Decimal,
    client_id: int | None,
    reject_reason: str | None,
) -> None:
    """Enforce Bitrix24-style mandatory fields for deal stages."""
    if deal_status == DealStatus.WON.value:
        if amount <= Decimal("0"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Deal amount must be greater than 0 to close as Won",
            )
        if not client_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Client is required to close deal as Won",
            )
    elif deal_status == DealStatus.LOST.value:
        if not reject_reason or not reject_reason.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Reject reason is required when deal is Lost",
            )


def _validate_lead_stage(lead_status: str, reject_reason: str | None) -> None:
    """Enforce mandatory reject reason when lead is marked Rejected."""
    has_reason = bool(reject_reason and reject_reason.strip())
    if lead_status == LeadStatus.REJECTED.value and not has_reason:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Reject reason is required when rejecting lead",
        )


# --- Clients ---


def list_clients(
    db: Session,
    user: User,
    search: str | None = None,
    company: str | None = None,
    sort_by: str = "created_at",
    order: str = "desc",
) -> list[Client]:
    """List clients visible to the user with search and sorting."""
    stmt = select(Client)
    if not _is_admin(user):
        stmt = stmt.where(Client.owner_id == user.id)
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Client.first_name.ilike(pattern),
                Client.last_name.ilike(pattern),
                Client.email.ilike(pattern),
                Client.company.ilike(pattern),
                Client.phone.ilike(pattern),
            )
        )
    if company:
        stmt = stmt.where(Client.company.ilike(f"%{company.strip()}%"))

    # Sorting
    sort_col = Client.created_at
    if sort_by in ("name", "first_name"):
        sort_col = Client.first_name
    elif sort_by == "email":
        sort_col = Client.email
    elif sort_by == "company":
        sort_col = Client.company

    if order.lower() == "asc":
        stmt = stmt.order_by(sort_col.asc())
    else:
        stmt = stmt.order_by(sort_col.desc())

    return list(db.scalars(stmt).all())


def create_client(db: Session, user: User, payload: ClientCreate) -> Client:
    """Create a new client for the authenticated user."""
    client = Client(owner_id=user.id, **payload.model_dump())
    db.add(client)
    db.commit()
    db.refresh(client)
    return client


def get_client(db: Session, user: User, client_id: int) -> Client:
    """Retrieve a single accessible client."""
    return _get_accessible_client(db, user, client_id)


def update_client(db: Session, user: User, client_id: int, payload: ClientUpdate) -> Client:
    """Update an accessible client."""
    client = _get_accessible_client(db, user, client_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(client, field, value)
    db.add(client)
    db.commit()
    db.refresh(client)
    return client


def delete_client(db: Session, user: User, client_id: int) -> None:
    """Delete an accessible client."""
    client = _get_accessible_client(db, user, client_id)
    db.delete(client)
    db.commit()


# --- Leads ---


def list_leads(
    db: Session,
    user: User,
    search: str | None = None,
    status_filter: str | None = None,
    tag: str | None = None,
    client_id: int | None = None,
    sort_by: str = "created_at",
    order: str = "desc",
) -> list[Lead]:
    """List leads visible to the user with search, filtering, and sorting."""
    stmt = select(Lead)
    if not _is_admin(user):
        stmt = stmt.where(Lead.owner_id == user.id)
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Lead.title.ilike(pattern),
                Lead.source.ilike(pattern),
                Lead.notes.ilike(pattern),
            )
        )
    if status_filter:
        stmt = stmt.where(Lead.status == status_filter)
    if tag:
        tag_pattern = f'%"{tag.strip()}"%'
        stmt = stmt.where(cast(Lead.tags, String).ilike(tag_pattern))
    if client_id is not None:
        stmt = stmt.where(Lead.client_id == client_id)

    # Sorting
    sort_col = Lead.created_at
    if sort_by == "title":
        sort_col = Lead.title
    elif sort_by == "status":
        sort_col = Lead.status

    if order.lower() == "asc":
        stmt = stmt.order_by(sort_col.asc())
    else:
        stmt = stmt.order_by(sort_col.desc())

    return list(db.scalars(stmt).all())


def create_lead(db: Session, user: User, payload: LeadCreate) -> Lead:
    """Create a new lead linked to an accessible client and log creation."""
    _get_accessible_client(db, user, payload.client_id)
    data = payload.model_dump()
    data["status"] = payload.status.value
    data["tags"] = payload.tags or []

    _validate_lead_stage(data["status"], data.get("reject_reason"))

    lead = Lead(owner_id=user.id, **data)
    db.add(lead)
    db.flush()
    _record_activity(
        db,
        user_id=user.id,
        entity_type="lead",
        entity_id=lead.id,
        action="created",
        new_value=lead.status,
    )
    db.commit()
    db.refresh(lead)
    return lead


def get_lead(db: Session, user: User, lead_id: int) -> Lead:
    """Retrieve a single accessible lead."""
    return _get_accessible_lead(db, user, lead_id)


def update_lead(db: Session, user: User, lead_id: int, payload: LeadUpdate) -> Lead:
    """Update an accessible lead and log status transitions."""
    lead = _get_accessible_lead(db, user, lead_id)
    old_status = lead.status
    updates = payload.model_dump(exclude_unset=True)

    if "client_id" in updates and updates["client_id"] is not None:
        _get_accessible_client(db, user, updates["client_id"])
    if "status" in updates and updates["status"] is not None:
        updates["status"] = updates["status"].value

    target_status = updates.get("status", lead.status)
    target_reject_reason = updates.get("reject_reason", lead.reject_reason)
    _validate_lead_stage(target_status, target_reject_reason)

    for field, value in updates.items():
        setattr(lead, field, value)
    db.add(lead)
    if lead.status != old_status:
        _record_activity(
            db,
            user_id=user.id,
            entity_type="lead",
            entity_id=lead.id,
            action="status_changed",
            old_value=old_status,
            new_value=lead.status,
        )
    db.commit()
    db.refresh(lead)
    return lead


def delete_lead(db: Session, user: User, lead_id: int) -> None:
    """Delete an accessible lead."""
    lead = _get_accessible_lead(db, user, lead_id)
    db.delete(lead)
    db.commit()


def convert_lead_to_deal(
    db: Session,
    user: User,
    lead_id: int,
    payload: LeadConvertRequest,
) -> Deal:
    """Atomically convert a lead to Converted status and create a linked deal.

    Carries over tags, notes, and comments to the created deal.
    """
    lead = _get_accessible_lead(db, user, lead_id)
    if lead.status == LeadStatus.CONVERTED.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Lead is already converted",
        )

    old_status = lead.status
    lead.status = LeadStatus.CONVERTED.value
    db.add(lead)

    deal = Deal(
        owner_id=lead.owner_id,
        client_id=lead.client_id,
        lead_id=lead.id,
        title=payload.title or lead.title,
        amount=payload.amount,
        status=DealStatus.NEW.value,
        notes=lead.notes,
        tags=list(lead.tags or []),
    )
    db.add(deal)
    db.flush()

    # Copy comments from lead to new deal
    lead_comments = db.scalars(
        select(Comment).where(Comment.entity_type == "lead", Comment.entity_id == lead.id)
    ).all()
    for lc in lead_comments:
        new_comment = Comment(
            user_id=lc.user_id,
            entity_type="deal",
            entity_id=deal.id,
            text=f"[Из лида] {lc.text}",
        )
        db.add(new_comment)

    _record_activity(
        db,
        user_id=user.id,
        entity_type="lead",
        entity_id=lead.id,
        action="converted",
        old_value=old_status,
        new_value=LeadStatus.CONVERTED.value,
    )
    _record_activity(
        db,
        user_id=user.id,
        entity_type="deal",
        entity_id=deal.id,
        action="created",
        new_value=deal.status,
    )

    db.commit()
    db.refresh(deal)
    return deal


# --- Deals ---


def list_deals(
    db: Session,
    user: User,
    search: str | None = None,
    status_filter: str | None = None,
    tag: str | None = None,
    client_id: int | None = None,
    sort_by: str = "created_at",
    order: str = "desc",
) -> list[Deal]:
    """List deals visible to the user with search, filtering, and sorting."""
    stmt = select(Deal)
    if not _is_admin(user):
        stmt = stmt.where(Deal.owner_id == user.id)
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(or_(Deal.title.ilike(pattern), Deal.notes.ilike(pattern)))
    if status_filter:
        stmt = stmt.where(Deal.status == status_filter)
    if tag:
        tag_pattern = f'%"{tag.strip()}"%'
        stmt = stmt.where(cast(Deal.tags, String).ilike(tag_pattern))
    if client_id is not None:
        stmt = stmt.where(Deal.client_id == client_id)

    # Sorting
    sort_col = Deal.created_at
    if sort_by == "amount":
        sort_col = Deal.amount
    elif sort_by == "title":
        sort_col = Deal.title
    elif sort_by == "status":
        sort_col = Deal.status

    if order.lower() == "asc":
        stmt = stmt.order_by(sort_col.asc())
    else:
        stmt = stmt.order_by(sort_col.desc())

    return list(db.scalars(stmt).all())


def create_deal(
    db: Session,
    user: User,
    payload: DealCreate,
    background_tasks: BackgroundTasks | None = None,
) -> Deal:
    """Create a new deal linked to an accessible client and optional lead."""
    _get_accessible_client(db, user, payload.client_id)
    if payload.lead_id is not None:
        _get_accessible_lead(db, user, payload.lead_id)
    data = payload.model_dump()
    data["status"] = payload.status.value
    data["tags"] = payload.tags or []

    _validate_deal_stage(
        data["status"],
        data["amount"],
        data["client_id"],
        data.get("reject_reason"),
    )

    deal = Deal(owner_id=user.id, **data)
    db.add(deal)
    db.flush()
    _record_activity(
        db,
        user_id=user.id,
        entity_type="deal",
        entity_id=deal.id,
        action="created",
        new_value=deal.status,
    )

    # If deal created directly into In Progress or Won, trigger automation
    if deal.status != DealStatus.NEW.value:
        automation.handle_deal_status_automation(
            db, deal, DealStatus.NEW.value, deal.status, user, background_tasks
        )

    db.commit()
    db.refresh(deal)
    return deal


def get_deal(db: Session, user: User, deal_id: int) -> Deal:
    """Retrieve a single accessible deal."""
    return _get_accessible_deal(db, user, deal_id)


def update_deal(
    db: Session,
    user: User,
    deal_id: int,
    payload: DealUpdate,
    background_tasks: BackgroundTasks | None = None,
) -> Deal:
    """Update an accessible deal, validate stages, and execute automation rules on status change."""
    deal = _get_accessible_deal(db, user, deal_id)
    old_status = deal.status
    updates = payload.model_dump(exclude_unset=True)

    if "client_id" in updates and updates["client_id"] is not None:
        _get_accessible_client(db, user, updates["client_id"])
    if "lead_id" in updates and updates["lead_id"] is not None:
        _get_accessible_lead(db, user, updates["lead_id"])
    if "status" in updates and updates["status"] is not None:
        updates["status"] = updates["status"].value

    target_status = updates.get("status", deal.status)
    target_amount = updates.get("amount", deal.amount)
    target_client_id = updates.get("client_id", deal.client_id)
    target_reject_reason = updates.get("reject_reason", deal.reject_reason)

    _validate_deal_stage(target_status, target_amount, target_client_id, target_reject_reason)

    for field, value in updates.items():
        setattr(deal, field, value)
    db.add(deal)

    if deal.status != old_status:
        _record_activity(
            db,
            user_id=user.id,
            entity_type="deal",
            entity_id=deal.id,
            action="status_changed",
            old_value=old_status,
            new_value=deal.status,
        )
        # Execute automation rules for the new stage
        automation.handle_deal_status_automation(
            db, deal, old_status, deal.status, user, background_tasks
        )

    db.commit()
    db.refresh(deal)
    return deal


def delete_deal(db: Session, user: User, deal_id: int) -> None:
    """Delete an accessible deal."""
    deal = _get_accessible_deal(db, user, deal_id)
    db.delete(deal)
    db.commit()


# --- Comments ---


def list_comments(
    db: Session,
    user: User,
    entity_type: str,
    entity_id: int,
) -> list[dict[str, Any]]:
    """List all manual comments for an entity visible to the user."""
    norm_type = entity_type.lower().rstrip("s")
    if norm_type in ("client", "lead", "deal"):
        entity_type = norm_type

    if entity_type == "client":
        _get_accessible_client(db, user, entity_id)
    elif entity_type == "lead":
        _get_accessible_lead(db, user, entity_id)
    elif entity_type == "deal":
        _get_accessible_deal(db, user, entity_id)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported entity type: {entity_type}",
        )

    stmt = (
        select(Comment)
        .options(joinedload(Comment.user))
        .where(Comment.entity_type == entity_type, Comment.entity_id == entity_id)
        .order_by(Comment.created_at.asc(), Comment.id.asc())
    )
    comments = db.scalars(stmt).all()
    return [
        {
            "id": c.id,
            "user_id": c.user_id,
            "entity_type": c.entity_type,
            "entity_id": c.entity_id,
            "text": c.text,
            "created_at": c.created_at,
            "user_full_name": c.user.full_name if c.user else None,
            "user_role": c.user.role if c.user else None,
        }
        for c in comments
    ]


def create_comment(
    db: Session,
    user: User,
    entity_type: str,
    entity_id: int,
    text: str,
) -> dict[str, Any]:
    """Add a manual manager comment to an accessible entity."""
    if not text or not text.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Comment text cannot be empty",
        )

    norm_type = entity_type.lower().rstrip("s")
    if norm_type in ("client", "lead", "deal"):
        entity_type = norm_type

    if entity_type == "client":
        _get_accessible_client(db, user, entity_id)
    elif entity_type == "lead":
        _get_accessible_lead(db, user, entity_id)
    elif entity_type == "deal":
        _get_accessible_deal(db, user, entity_id)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported entity type: {entity_type}",
        )

    comment = Comment(
        user_id=user.id,
        entity_type=entity_type,
        entity_id=entity_id,
        text=text.strip(),
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)

    return {
        "id": comment.id,
        "user_id": comment.user_id,
        "entity_type": comment.entity_type,
        "entity_id": comment.entity_id,
        "text": comment.text,
        "created_at": comment.created_at,
        "user_full_name": user.full_name,
        "user_role": user.role,
    }


# --- Audit History ---


def get_entity_history(
    db: Session,
    user: User,
    entity_type: str,
    entity_id: int,
) -> list[ActivityLog]:
    """Return chronological audit log for a client, lead, or deal."""
    if entity_type == "client":
        _get_accessible_client(db, user, entity_id)
    elif entity_type == "lead":
        _get_accessible_lead(db, user, entity_id)
    elif entity_type == "deal":
        _get_accessible_deal(db, user, entity_id)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported entity type",
        )

    stmt = (
        select(ActivityLog)
        .where(ActivityLog.entity_type == entity_type, ActivityLog.entity_id == entity_id)
        .order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc())
    )
    return list(db.scalars(stmt).all())
