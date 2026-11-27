from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field


class StatusCount(BaseModel):
    """Count of records per status."""

    status: str
    count: int


class RecentActivityItem(BaseModel):
    """Recent activity entry for dashboard feed."""

    entity_type: str
    entity_id: int
    title: str
    status: str | None = None
    created_at: datetime


class DashboardStats(BaseModel):
    """Aggregated CRM statistics for the authenticated user."""

    total_clients: int
    total_leads: int
    active_deals: int
    won_deals: int
    total_revenue: Decimal
    leads_by_status: list[StatusCount]
    deals_by_status: list[StatusCount]
    recent_activity: list[RecentActivityItem]

    overdue_tasks_count: int = 0
    deals_without_tasks_count: int = 0
    deals_without_tasks: list[dict[str, Any]] = Field(default_factory=list)
    stale_leads_count: int = 0
    stale_leads: list[dict[str, Any]] = Field(default_factory=list)
    funnel_conversion: dict[str, float] = Field(default_factory=dict)
