from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

router = APIRouter(tags=["Pages"])
templates = Jinja2Templates(directory="app/templates")


@router.get("/", response_class=HTMLResponse)
def root() -> RedirectResponse:
    """Redirect root URL to the dashboard."""
    return RedirectResponse(url="/dashboard")


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request) -> HTMLResponse:
    """Render login page."""
    return templates.TemplateResponse(request, "login.html")


@router.get("/register", response_class=HTMLResponse)
def register_page(request: Request) -> HTMLResponse:
    """Render registration page."""
    return templates.TemplateResponse(request, "register.html")


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(request: Request) -> HTMLResponse:
    """Render dashboard page."""
    return templates.TemplateResponse(request, "dashboard.html", {"active_page": "dashboard"})


@router.get("/clients", response_class=HTMLResponse)
def clients_page(request: Request) -> HTMLResponse:
    """Render clients page."""
    return templates.TemplateResponse(request, "clients.html", {"active_page": "clients"})


@router.get("/leads", response_class=HTMLResponse)
def leads_page(request: Request) -> HTMLResponse:
    """Render leads page."""
    return templates.TemplateResponse(request, "leads.html", {"active_page": "leads"})


@router.get("/deals", response_class=HTMLResponse)
def deals_page(request: Request) -> HTMLResponse:
    """Render deals page."""
    return templates.TemplateResponse(request, "deals.html", {"active_page": "deals"})


@router.get("/tasks", response_class=HTMLResponse)
def tasks_page(request: Request) -> HTMLResponse:
    """Render tasks follow-up page."""
    return templates.TemplateResponse(request, "tasks.html", {"active_page": "tasks"})


@router.get("/profile", response_class=HTMLResponse)
def profile_page(request: Request) -> HTMLResponse:
    """Render profile page."""
    return templates.TemplateResponse(request, "profile.html", {"active_page": "profile"})
