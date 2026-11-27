import asyncio
import logging
import os
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.core.config import get_settings
from app.database import SessionLocal
from app.routers import (
    auth,
    clients,
    comments,
    dashboard,
    deals,
    history,
    leads,
    pages,
    tasks,
    telegram,
)
from app.services.telegram_handler import process_telegram_update

logger = logging.getLogger("dev_crm")
settings = get_settings()

is_production = settings.app_env.lower() == "production"


async def _run_telegram_polling_task():
    """Background task for Telegram long polling in development mode."""
    bot_token = settings.telegram_bot_token or settings.tg_bot_token
    if not bot_token:
        logger.info("Telegram polling skipped: TELEGRAM_BOT_TOKEN not configured.")
        return

    logger.info("Starting Telegram Bot background long polling...")
    offset = 0
    while True:
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(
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
                            res = await process_telegram_update(update, db)
                            logger.info("[Telegram update %s] %s", update["update_id"], res)
                        except Exception as err:
                            logger.error(
                                "Error handling Telegram update %s: %s",
                                update["update_id"],
                                err,
                            )
                        finally:
                            db.close()
                elif resp.status_code == 409:
                    logger.warning("Telegram conflict (webhook might be active). Waiting...")
                    await asyncio.sleep(4)
                else:
                    await asyncio.sleep(2)
        except asyncio.CancelledError:
            logger.info("Telegram background polling stopped.")
            break
        except Exception as exc:
            logger.warning("Telegram polling error: %s", exc)
            await asyncio.sleep(3)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifecycle hooks."""
    if is_production and settings.secret_key == "dev-secret-key-change-in-production":  # nosec B105
        logger.warning(
            "CRITICAL SECURITY WARNING: Production environment detected with default SECRET_KEY! "
            "Set a strong secret key in your .env immediately."
        )

    # Start Telegram polling automatically if enabled and not disabled for testing
    tg_task = None
    bot_token = settings.telegram_bot_token or settings.tg_bot_token
    enable_polling = os.getenv("ENABLE_TG_POLLING", "true").lower() in ("true", "1", "yes")

    # In reload mode Uvicorn spawns child workers; only start in the running worker
    if bot_token and enable_polling and not is_production:
        tg_task = asyncio.create_task(_run_telegram_polling_task())

    yield

    if tg_task:
        tg_task.cancel()
        try:
            await tg_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    docs_url=None if is_production else "/api/docs",
    redoc_url=None if is_production else "/api/redoc",
    openapi_url=None if is_production else "/openapi.json",
    lifespan=lifespan,
)

# CORS Middleware
origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
if not origins or "*" in origins:
    origins = ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="app/static"), name="static")

app.include_router(auth.router)
app.include_router(clients.router)
app.include_router(leads.router)
app.include_router(deals.router)
app.include_router(tasks.router)
app.include_router(dashboard.router)
app.include_router(comments.router)
app.include_router(telegram.router)
app.include_router(history.router)
app.include_router(pages.router)


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """Healthcheck endpoint for Docker and CI."""
    return {"status": "ok"}
