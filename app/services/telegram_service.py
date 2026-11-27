import html
import logging
from typing import Any

import httpx

from app.core.config import get_settings

logger = logging.getLogger("telegram_service")


async def send_telegram_message(
    text: str,
    reply_markup: dict[str, Any] | None = None,
    chat_id: str | None = None,
) -> bool:
    """Send HTML-formatted text notification via Telegram Bot API safely.

    Never raises an exception; logs warning if delivery fails or credentials are missing.
    """
    settings = get_settings()
    bot_token = settings.telegram_bot_token or settings.tg_bot_token
    target_chat = chat_id or settings.telegram_chat_id or settings.tg_chat_id

    if not bot_token or not target_chat:
        logger.debug("Telegram notification skipped: bot token or chat ID is not configured.")
        return False

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload: dict[str, Any] = {
        "chat_id": target_chat,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup

    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code != 200:
                logger.warning(
                    "Telegram API returned non-200 status %s: %s",
                    resp.status_code,
                    resp.text[:200],
                )
                return False
            return True
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to send Telegram notification: %s", exc)
        return False


async def edit_telegram_message(
    chat_id: str | int,
    message_id: int,
    text: str,
    reply_markup: dict[str, Any] | None = None,
) -> bool:
    """Edit existing Telegram message text and optional reply markup."""
    settings = get_settings()
    bot_token = settings.telegram_bot_token or settings.tg_bot_token
    if not bot_token:
        return False

    url = f"https://api.telegram.org/bot{bot_token}/editMessageText"
    payload: dict[str, Any] = {
        "chat_id": chat_id,
        "message_id": message_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup

    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.post(url, json=payload)
            return resp.status_code == 200
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to edit Telegram message: %s", exc)
        return False


async def answer_callback_query(
    callback_query_id: str,
    text: str | None = None,
) -> bool:
    """Acknowledge Telegram callback query button click."""
    settings = get_settings()
    bot_token = settings.telegram_bot_token or settings.tg_bot_token
    if not bot_token:
        return False

    url = f"https://api.telegram.org/bot{bot_token}/answerCallbackQuery"
    payload: dict[str, Any] = {"callback_query_id": callback_query_id}
    if text:
        payload["text"] = text

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(url, json=payload)
            return resp.status_code == 200
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to answer callback query: %s", exc)
        return False


async def notify_new_lead(
    lead_title: str,
    client_name: str,
    source: str | None,
    owner_name: str,
    client_phone: str | None = None,
    tags: list[str] | None = None,
    lead_id: int | None = None,
    chat_id: str | None = None,
) -> None:
    """Send alert when a new lead is added, including inline buttons."""
    safe_title = html.escape(lead_title)
    safe_client = html.escape(client_name)
    safe_owner = html.escape(owner_name)
    safe_source = html.escape(source or "Не указан")
    safe_phone = html.escape(client_phone or "Не указан")
    tags_str = ", ".join(tags) if tags else "—"
    safe_tags = html.escape(tags_str)

    text = (
        f"🎯 <b>Новый лид в DEV CRM!</b>\n\n"
        f"• <b>Лид:</b> {safe_title}\n"
        f"• <b>Клиент:</b> {safe_client}\n"
        f"• <b>Телефон:</b> {safe_phone}\n"
        f"• <b>Теги:</b> {safe_tags}\n"
        f"• <b>Источник:</b> {safe_source}\n"
        f"• <b>Менеджер:</b> {safe_owner}"
    )

    reply_markup: dict[str, Any] | None = None
    if lead_id:
        reply_markup = {
            "inline_keyboard": [
                [
                    {
                        "text": "✅ Взять в работу",
                        "callback_data": f"lead_progress:{lead_id}",
                    },
                    {
                        "text": "💼 В сделку",
                        "callback_data": f"lead_convert:{lead_id}",
                    },
                ]
            ]
        }

    await send_telegram_message(text, reply_markup=reply_markup, chat_id=chat_id)


async def notify_deal_in_progress(
    deal_title: str,
    client_name: str,
    owner_name: str,
    chat_id: str | None = None,
) -> None:
    """Send alert when a deal status is changed to In Progress."""
    safe_title = html.escape(deal_title)
    safe_client = html.escape(client_name)
    safe_owner = html.escape(owner_name)

    text = (
        f"⚡ <b>Сделка переведена в работу!</b>\n\n"
        f"• <b>Сделка:</b> {safe_title}\n"
        f"• <b>Клиент:</b> {safe_client}\n"
        f"• <b>Менеджер:</b> {safe_owner}\n"
        f"<i>Робот автоматически создал задачу: «Связаться по договору» (+1 день).</i>"
    )
    await send_telegram_message(text, chat_id=chat_id)


async def notify_deal_won(
    deal_title: str,
    amount_str: str,
    client_name: str,
    owner_name: str,
    chat_id: str | None = None,
) -> None:
    """Send celebration alert when a deal status is set to Won."""
    safe_title = html.escape(deal_title)
    safe_client = html.escape(client_name)
    safe_owner = html.escape(owner_name)

    text = (
        f"🎉 <b>Сделка выиграна в DEV CRM!</b>\n\n"
        f"• <b>Сделка:</b> {safe_title}\n"
        f"• <b>Сумма:</b> ${amount_str}\n"
        f"• <b>Клиент:</b> {safe_client}\n"
        f"• <b>Менеджер:</b> {safe_owner}\n"
        f"<i>Робот автоматически создал задачу: «Выставить счёт и закрывающие документы».</i>"
    )
    await send_telegram_message(text, chat_id=chat_id)


async def notify_deal_lost(
    deal_title: str,
    reject_reason: str,
    client_name: str,
    owner_name: str,
    chat_id: str | None = None,
) -> None:
    """Send alert when a deal status is set to Lost."""
    safe_title = html.escape(deal_title)
    safe_reason = html.escape(reject_reason or "Причина не указана")
    safe_client = html.escape(client_name)
    safe_owner = html.escape(owner_name)

    text = (
        f"❌ <b>Сделка проиграна в DEV CRM</b>\n\n"
        f"• <b>Сделка:</b> {safe_title}\n"
        f"• <b>Клиент:</b> {safe_client}\n"
        f"• <b>Причина:</b> {safe_reason}\n"
        f"• <b>Менеджер:</b> {safe_owner}"
    )
    await send_telegram_message(text, chat_id=chat_id)


async def notify_overdue_tasks(
    tasks_data: list[dict[str, Any]],
    chat_id: str | None = None,
) -> None:
    """Send summary of overdue tasks."""
    if not tasks_data:
        text = "✅ <b>В DEV CRM нет просроченных задач!</b> Все задачи выполняются вовремя."
        await send_telegram_message(text, chat_id=chat_id)
        return

    lines = [f"⚠️ <b>Просроченные задачи в DEV CRM ({len(tasks_data)} шт.):</b>\n"]
    for t in tasks_data[:10]:
        title = html.escape(str(t.get("title", "")))
        due = html.escape(str(t.get("due_date", "Без даты")))
        client = html.escape(str(t.get("client_name") or "—"))
        lines.append(f"• <b>{title}</b> (Срок: {due}, Клиент: {client})")

    if len(tasks_data) > 10:
        lines.append(f"\n<i>...и ещё {len(tasks_data) - 10} задач(и)</i>")

    text = "\n".join(lines)
    await send_telegram_message(text, chat_id=chat_id)
