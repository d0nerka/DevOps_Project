import asyncio
import os
import socket
import subprocess
import sys
import time
from datetime import date, timedelta
from decimal import Decimal

import httpx
import uvicorn
from sqlalchemy import func, inspect, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.database import Base, SessionLocal, engine
from app.models.client import Client
from app.models.deal import Deal, DealStatus
from app.models.lead import Lead, LeadStatus
from app.models.task import Task
from app.models.user import User, UserRole
from app.services.telegram_handler import process_telegram_update


def seed_demo_data(db: Session, owner_id: int) -> None:
    """Populate realistic demo clients, leads, deals, and tasks for the demo admin."""
    client_count = db.scalar(select(func.count(Client.id)).where(Client.owner_id == owner_id)) or 0
    if client_count > 0:
        return

    clients = [
        Client(
            owner_id=owner_id,
            first_name="Алихан",
            last_name="Нурланов",
            email="a.nurlanov@qaztech.kz",
            phone="+7 701 555 0101",
            company="QazTech Solutions",
        ),
        Client(
            owner_id=owner_id,
            first_name="Елена",
            last_name="Соколова",
            email="elena@cloudnine.io",
            phone="+7 702 555 0102",
            company="CloudNine",
        ),
        Client(
            owner_id=owner_id,
            first_name="Marcus",
            last_name="Vance",
            email="m.vance@vertexlabs.com",
            phone="+1 415 555 0199",
            company="Vertex Labs",
        ),
        Client(
            owner_id=owner_id,
            first_name="Айгерим",
            last_name="Касымова",
            email="aigerim@nomadpay.kz",
            phone="+7 777 555 0144",
            company="NomadPay",
        ),
        Client(
            owner_id=owner_id,
            first_name="Дмитрий",
            last_name="Волков",
            email="d.volkov@finbridge.ru",
            phone="+7 903 555 0188",
            company="FinBridge",
        ),
        Client(
            owner_id=owner_id,
            first_name="Sophia",
            last_name="Chen",
            email="sophia@nexusai.dev",
            phone="+1 650 555 0133",
            company="Nexus AI",
        ),
    ]
    db.add_all(clients)
    db.flush()

    leads = [
        Lead(
            owner_id=owner_id,
            client_id=clients[0].id,
            title="Внедрение корпоративной CRM",
            status=LeadStatus.QUALIFIED.value,
            source="Website",
            tags=["VIP", "Интеграции"],
        ),
        Lead(
            owner_id=owner_id,
            client_id=clients[1].id,
            title="Миграция инфраструктуры в облако",
            status=LeadStatus.CONVERTED.value,
            source="Referral",
            tags=["Срочно"],
        ),
        Lead(
            owner_id=owner_id,
            client_id=clients[2].id,
            title="Enterprise API интеграция",
            status=LeadStatus.IN_PROGRESS.value,
            source="LinkedIn",
            tags=["Интеграции"],
        ),
        Lead(
            owner_id=owner_id,
            client_id=clients[3].id,
            title="Автоматизация платёжного шлюза",
            status=LeadStatus.NEW.value,
            source="Conference",
            tags=["Сайты"],
        ),
        Lead(
            owner_id=owner_id,
            client_id=clients[4].id,
            title="Аудит безопасности и CI/CD",
            status=LeadStatus.IN_PROGRESS.value,
            source="Website",
            tags=["VIP"],
        ),
        Lead(
            owner_id=owner_id,
            client_id=clients[5].id,
            title="Пилот AI-ассистента поддержки",
            status=LeadStatus.REJECTED.value,
            source="Cold Outreach",
            tags=["Сайты"],
            reject_reason="Высокая стоимость решения",
        ),
    ]
    db.add_all(leads)
    db.flush()

    deals = [
        Deal(
            owner_id=owner_id,
            client_id=clients[1].id,
            lead_id=leads[1].id,
            title="CloudNine Annual License",
            amount=Decimal("24000.00"),
            status=DealStatus.WON.value,
            tags=["VIP"],
        ),
        Deal(
            owner_id=owner_id,
            client_id=clients[0].id,
            lead_id=leads[0].id,
            title="QazTech CRM Rollout",
            amount=Decimal("18500.00"),
            status=DealStatus.WON.value,
            tags=["VIP", "Интеграции"],
        ),
        Deal(
            owner_id=owner_id,
            client_id=clients[2].id,
            lead_id=leads[2].id,
            title="Vertex Labs API Package",
            amount=Decimal("12000.00"),
            status=DealStatus.IN_PROGRESS.value,
            tags=["Интеграции"],
        ),
        Deal(
            owner_id=owner_id,
            client_id=clients[3].id,
            lead_id=leads[3].id,
            title="NomadPay Gateway Setup",
            amount=Decimal("9500.00"),
            status=DealStatus.NEW.value,
            tags=["Срочно"],
        ),
        Deal(
            owner_id=owner_id,
            client_id=clients[4].id,
            lead_id=leads[4].id,
            title="FinBridge DevSecOps",
            amount=Decimal("15000.00"),
            status=DealStatus.IN_PROGRESS.value,
            tags=["VIP"],
        ),
        Deal(
            owner_id=owner_id,
            client_id=clients[5].id,
            lead_id=leads[5].id,
            title="Nexus AI Pilot",
            amount=Decimal("6000.00"),
            status=DealStatus.LOST.value,
            tags=["Сайты"],
            reject_reason="Выбрали внутреннюю разработку",
        ),
    ]
    db.add_all(deals)
    db.flush()

    today = date.today()
    tasks = [
        Task(
            owner_id=owner_id,
            client_id=clients[0].id,
            deal_id=deals[1].id,
            title="Подписать акт приёмки внедрения с QazTech",
            due_date=today,
            is_done=False,
        ),
        Task(
            owner_id=owner_id,
            client_id=clients[2].id,
            deal_id=deals[2].id,
            title="Технический созвон по REST API квотам",
            due_date=today + timedelta(days=2),
            is_done=False,
        ),
        Task(
            owner_id=owner_id,
            client_id=clients[4].id,
            deal_id=deals[4].id,
            title="Отправить чек-лист аудита безопасности FinBridge",
            due_date=today - timedelta(days=1),
            is_done=False,
        ),
        Task(
            owner_id=owner_id,
            client_id=clients[3].id,
            deal_id=deals[3].id,
            title="Связаться с NomadPay по тестовому платежу",
            due_date=today - timedelta(days=2),
            is_done=False,
        ),
        Task(
            owner_id=owner_id,
            client_id=clients[1].id,
            deal_id=deals[0].id,
            title="Выставить счёт на ежегодную подписку",
            due_date=today - timedelta(days=3),
            is_done=True,
        ),
        Task(
            owner_id=owner_id,
            client_id=clients[5].id,
            deal_id=deals[5].id,
            title="Подготовить аналитический отчёт по пилоту Nexus AI",
            due_date=today,
            is_done=True,
        ),
    ]
    db.add_all(tasks)
    db.commit()


def _ensure_dev_schema() -> None:
    """Ensure database schema is up to date using Alembic migrations."""
    from alembic import command
    from alembic.config import Config

    inspector = inspect(engine)
    table_names = inspector.get_table_names()

    alembic_cfg = Config("alembic.ini")
    if "users" in table_names and "alembic_version" not in table_names:
        command.stamp(alembic_cfg, "head")
        return

    try:
        command.upgrade(alembic_cfg, "head")
    except Exception:  # noqa: BLE001
        Base.metadata.create_all(bind=engine)


def init_dev_db() -> None:
    """Create database tables and seed a default dev admin user with demo data."""
    _ensure_dev_schema()
    db = SessionLocal()
    try:
        primary_admin_email = "admin@devcrm.local"
        admin = db.scalar(
            select(User).where(
                (User.email == primary_admin_email) | (User.email == "admin@minicrm.local")
            )
        )
        if admin is None:
            admin = User(
                email=primary_admin_email,
                full_name="Demo Admin",
                hashed_password=hash_password("admin123"),
                role=UserRole.ADMIN.value,
            )
            db.add(admin)
            db.commit()
            db.refresh(admin)
            print(f"Created dev user: {primary_admin_email} / admin123")
        else:
            admin.role = UserRole.ADMIN.value
            db.commit()
        seed_demo_data(db, admin.id)
    finally:
        db.close()


def free_port(port: int = 8000) -> None:
    """Check if the port is in use and attempt to terminate the occupying process."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex(("127.0.0.1", port)) != 0:
            return

    print(f"Port {port} is occupied by another process. Freeing port...")
    try:
        pid_output = subprocess.check_output(["lsof", "-ti", f":{port}"], text=True).strip()
        pids = [p for p in pid_output.splitlines() if p.isdigit()]
        my_pid = str(os.getpid())
        for pid in pids:
            if pid != my_pid:
                subprocess.call(["kill", "-9", pid])
    except Exception:  # noqa: BLE001
        pass


def run_telegram_polling() -> None:
    """Run Telegram Bot in Long Polling mode for local testing without public IP."""
    settings = get_settings()
    bot_token = settings.telegram_bot_token or settings.tg_bot_token
    if not bot_token:
        print("ERROR: TELEGRAM_BOT_TOKEN is not configured in .env!")
        print("Set TELEGRAM_BOT_TOKEN in .env to run Telegram long polling.")
        raise SystemExit(1)

    init_dev_db()

    print("Checking Telegram Bot credentials...")
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(f"https://api.telegram.org/bot{bot_token}/getMe")
            if resp.status_code != 200:
                print(f"ERROR: Failed to connect to Telegram API. Status: {resp.status_code}")
                print(resp.text)
                raise SystemExit(1)
            bot_info = resp.json().get("result", {})
            bot_name = bot_info.get("first_name", "Bot")
            username = bot_info.get("username", "unknown")
            print(f"Connected as @{username} ({bot_name})!")
    except Exception as e:
        print(f"Network error connecting to Telegram: {e}")
        raise SystemExit(1) from e

    print("🤖 DEV CRM Telegram Bot long polling started.")
    print("Listening for commands: /start, /stats, /lead, and inline buttons...")
    print("Press Ctrl+C to stop.\n")

    offset = 0
    while True:
        try:
            with httpx.Client(timeout=30.0) as client:
                resp = client.get(
                    f"https://api.telegram.org/bot{bot_token}/getUpdates",
                    params={"offset": offset, "timeout": 20},
                )
                if resp.status_code == 200:
                    data = resp.json()
                    updates = data.get("result", [])
                    for update in updates:
                        offset = update["update_id"] + 1
                        db = SessionLocal()
                        try:
                            res = asyncio.run(process_telegram_update(update, db))
                            print(f"[Update {update['update_id']}] processed: {res}")
                        except Exception as err:
                            print(f"Error handling update {update['update_id']}: {err}")
                        finally:
                            db.close()
                elif resp.status_code == 409:
                    print("Conflict (webhook might be active). Waiting...")
                    time.sleep(3)
                else:
                    print(f"Telegram returned status {resp.status_code}: {resp.text[:100]}")
                    time.sleep(2)
        except KeyboardInterrupt:
            print("\nStopping Telegram bot polling. Goodbye!")
            break
        except Exception as e:
            print(f"Polling loop error: {e}")
            time.sleep(2)


def main() -> None:
    """Entry point for running the app, tests, linter, or telegram polling."""
    command = sys.argv[1] if len(sys.argv) > 1 else "serve"

    if command == "serve":
        free_port(8000)
        init_dev_db()
        uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
    elif command in ("tg_poll", "telegram_poll", "tg"):
        run_telegram_polling()
    elif command == "test":
        raise SystemExit(subprocess.call([sys.executable, "-m", "pytest", "-v"]))
    elif command == "lint":
        code = subprocess.call([sys.executable, "-m", "ruff", "check", "."])
        if code != 0:
            raise SystemExit(code)
        raise SystemExit(subprocess.call([sys.executable, "-m", "ruff", "format", "--check", "."]))
    else:
        print(f"Unknown command: {command}")
        print("Usage: python run.py [serve|tg_poll|test|lint]")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
