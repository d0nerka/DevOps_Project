from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.client import Client
from app.models.deal import Deal, DealStatus
from app.models.lead import Lead, LeadStatus
from app.models.task import Task
from app.models.user import User, UserRole
from app.schemas.dashboard import DashboardStats, RecentActivityItem, StatusCount


def get_dashboard_stats(db: Session, user: User) -> DashboardStats:
    """Compute aggregated CRM metrics, attention items, conversion rates, and recent activity."""
    is_admin = user.role == UserRole.ADMIN.value
    today = date.today()
    three_days_ago = datetime.now(UTC) - timedelta(days=3)

    client_count_stmt = select(func.count(Client.id))
    lead_count_stmt = select(func.count(Lead.id))
    active_deals_stmt = select(func.count(Deal.id)).where(
        Deal.status.in_([DealStatus.NEW.value, DealStatus.IN_PROGRESS.value])
    )
    won_deals_stmt = select(func.count(Deal.id)).where(Deal.status == DealStatus.WON.value)
    revenue_stmt = select(func.coalesce(func.sum(Deal.amount), 0)).where(
        Deal.status == DealStatus.WON.value
    )
    lead_group_stmt = select(Lead.status, func.count(Lead.id)).group_by(Lead.status)
    deal_group_stmt = select(Deal.status, func.count(Deal.id)).group_by(Deal.status)
    recent_clients_stmt = select(Client).order_by(Client.created_at.desc()).limit(5)
    recent_leads_stmt = select(Lead).order_by(Lead.created_at.desc()).limit(5)
    recent_deals_stmt = select(Deal).order_by(Deal.created_at.desc()).limit(5)

    # 1. Overdue tasks count
    overdue_stmt = (
        select(func.count(Task.id))
        .where(Task.is_done.is_(False))
        .where(Task.due_date.is_not(None))
        .where(Task.due_date < today)
    )

    if not is_admin:
        client_count_stmt = client_count_stmt.where(Client.owner_id == user.id)
        lead_count_stmt = lead_count_stmt.where(Lead.owner_id == user.id)
        active_deals_stmt = active_deals_stmt.where(Deal.owner_id == user.id)
        won_deals_stmt = won_deals_stmt.where(Deal.owner_id == user.id)
        revenue_stmt = revenue_stmt.where(Deal.owner_id == user.id)
        lead_group_stmt = lead_group_stmt.where(Lead.owner_id == user.id)
        deal_group_stmt = deal_group_stmt.where(Deal.owner_id == user.id)
        recent_clients_stmt = recent_clients_stmt.where(Client.owner_id == user.id)
        recent_leads_stmt = recent_leads_stmt.where(Lead.owner_id == user.id)
        recent_deals_stmt = recent_deals_stmt.where(Deal.owner_id == user.id)
        overdue_stmt = overdue_stmt.where(Task.owner_id == user.id)

    total_clients = db.scalar(client_count_stmt) or 0
    total_leads = db.scalar(lead_count_stmt) or 0
    active_deals = db.scalar(active_deals_stmt) or 0
    won_deals = db.scalar(won_deals_stmt) or 0
    total_revenue = db.scalar(revenue_stmt) or Decimal("0.00")
    overdue_tasks_count = db.scalar(overdue_stmt) or 0

    lead_rows = db.execute(lead_group_stmt).all()
    lead_counts = {row[0]: row[1] for row in lead_rows}
    # Ensure all canonical lead statuses are present and in canonical order
    canonical_lead_statuses = [
        LeadStatus.NEW.value,
        LeadStatus.IN_PROGRESS.value,
        LeadStatus.QUALIFIED.value,
        LeadStatus.CONVERTED.value,
        LeadStatus.REJECTED.value,
    ]
    leads_by_status = [
        StatusCount(status=st, count=lead_counts.get(st, 0)) for st in canonical_lead_statuses
    ]

    deal_rows = db.execute(deal_group_stmt).all()
    deal_counts = {row[0]: row[1] for row in deal_rows}
    # Ensure all canonical deal statuses are present and in canonical order
    canonical_deal_statuses = [
        DealStatus.NEW.value,
        DealStatus.IN_PROGRESS.value,
        DealStatus.WON.value,
        DealStatus.LOST.value,
    ]
    deals_by_status = [
        StatusCount(status=st, count=deal_counts.get(st, 0)) for st in canonical_deal_statuses
    ]

    # 2. Deals without open tasks (status New or In Progress)
    active_deals_query = (
        select(Deal)
        .options(joinedload(Deal.client))
        .where(Deal.status.in_([DealStatus.NEW.value, DealStatus.IN_PROGRESS.value]))
    )
    if not is_admin:
        active_deals_query = active_deals_query.where(Deal.owner_id == user.id)
    all_active_deals = db.scalars(active_deals_query).unique().all()

    deals_without_tasks_list: list[dict[str, Any]] = []
    for d in all_active_deals:
        # Check if deal has any open tasks
        open_task_stmt = select(func.count(Task.id)).where(
            Task.deal_id == d.id,
            Task.is_done.is_(False),
        )
        if (db.scalar(open_task_stmt) or 0) == 0:
            client_name = f"{d.client.first_name} {d.client.last_name}" if d.client else None
            deals_without_tasks_list.append(
                {
                    "id": d.id,
                    "title": d.title,
                    "amount": float(d.amount),
                    "status": d.status,
                    "client_id": d.client_id,
                    "client_name": client_name,
                    "created_at": d.created_at.isoformat() if d.created_at else None,
                }
            )

    # 3. Stale leads (New or In Progress without updates for > 3 days)
    stale_leads_query = (
        select(Lead)
        .options(joinedload(Lead.client))
        .where(Lead.status.in_([LeadStatus.NEW.value, LeadStatus.IN_PROGRESS.value]))
        .where(func.coalesce(Lead.updated_at, Lead.created_at) < three_days_ago)
    )
    if not is_admin:
        stale_leads_query = stale_leads_query.where(Lead.owner_id == user.id)
    stale_leads_objs = db.scalars(stale_leads_query).unique().all()

    stale_leads_list: list[dict[str, Any]] = []
    now_naive = datetime.now()
    for lead_item in stale_leads_objs:
        client_name = (
            f"{lead_item.client.first_name} {lead_item.client.last_name}"
            if lead_item.client
            else None
        )
        last_dt = lead_item.updated_at or lead_item.created_at
        if last_dt and last_dt.tzinfo:
            last_dt = last_dt.astimezone(UTC).replace(tzinfo=None)
        days_stale = (now_naive - last_dt).days if last_dt else 3
        stale_leads_list.append(
            {
                "id": lead_item.id,
                "title": lead_item.title,
                "status": lead_item.status,
                "client_id": lead_item.client_id,
                "client_name": client_name,
                "days_stale": max(3, days_stale),
                "created_at": lead_item.created_at.isoformat() if lead_item.created_at else None,
            }
        )

    # 4. Funnel conversion rates (in %)
    # Leads: Total, Converted rate
    total_lead_records = sum(lead_counts.values()) or total_leads
    converted_leads = lead_counts.get(LeadStatus.CONVERTED.value, 0)
    lead_conversion_rate = (
        round((converted_leads / total_lead_records) * 100, 1) if total_lead_records > 0 else 0.0
    )

    # Deals: Total, Won rate
    total_deal_records = sum(deal_counts.values())
    won_deal_count = deal_counts.get(DealStatus.WON.value, 0)
    deal_win_rate = (
        round((won_deal_count / total_deal_records) * 100, 1) if total_deal_records > 0 else 0.0
    )

    # Deals: In Progress rate
    in_progress_deals = deal_counts.get(DealStatus.IN_PROGRESS.value, 0)
    deal_in_progress_rate = (
        round((in_progress_deals / total_deal_records) * 100, 1) if total_deal_records > 0 else 0.0
    )

    funnel_conversion = {
        "lead_to_deal_rate": lead_conversion_rate,
        "deal_win_rate": deal_win_rate,
        "deal_in_progress_rate": deal_in_progress_rate,
    }

    # 5. Recent activity
    recent_clients = db.scalars(recent_clients_stmt).all()
    recent_leads = db.scalars(recent_leads_stmt).all()
    recent_deals = db.scalars(recent_deals_stmt).all()

    activities: list[RecentActivityItem] = []
    for c in recent_clients:
        activities.append(
            RecentActivityItem(
                entity_type="client",
                entity_id=c.id,
                title=f"{c.first_name} {c.last_name}",
                created_at=c.created_at,
            )
        )
    for lead in recent_leads:
        activities.append(
            RecentActivityItem(
                entity_type="lead",
                entity_id=lead.id,
                title=lead.title,
                status=lead.status,
                created_at=lead.created_at,
            )
        )
    for deal in recent_deals:
        activities.append(
            RecentActivityItem(
                entity_type="deal",
                entity_id=deal.id,
                title=deal.title,
                status=deal.status,
                created_at=deal.created_at,
            )
        )

    activities.sort(key=lambda item: item.created_at, reverse=True)

    return DashboardStats(
        total_clients=total_clients,
        total_leads=total_leads,
        active_deals=active_deals,
        won_deals=won_deals,
        total_revenue=Decimal(total_revenue),
        leads_by_status=leads_by_status,
        deals_by_status=deals_by_status,
        recent_activity=activities[:8],
        overdue_tasks_count=overdue_tasks_count,
        deals_without_tasks_count=len(deals_without_tasks_list),
        deals_without_tasks=deals_without_tasks_list,
        stale_leads_count=len(stale_leads_list),
        stale_leads=stale_leads_list,
        funnel_conversion=funnel_conversion,
    )
