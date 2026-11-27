from app.schemas.auth import TokenResponse, UserLogin, UserOut, UserRegister, UserUpdate
from app.schemas.client import ClientCreate, ClientOut, ClientUpdate
from app.schemas.dashboard import DashboardStats, RecentActivityItem, StatusCount
from app.schemas.deal import DealCreate, DealOut, DealUpdate
from app.schemas.lead import LeadCreate, LeadOut, LeadUpdate
from app.schemas.task import TaskCreate, TaskOut, TaskUpdate

__all__ = [
    "UserRegister",
    "UserLogin",
    "UserUpdate",
    "UserOut",
    "TokenResponse",
    "ClientCreate",
    "ClientUpdate",
    "ClientOut",
    "LeadCreate",
    "LeadUpdate",
    "LeadOut",
    "DealCreate",
    "DealUpdate",
    "DealOut",
    "TaskCreate",
    "TaskUpdate",
    "TaskOut",
    "DashboardStats",
    "StatusCount",
    "RecentActivityItem",
]
