import html
import logging
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.activity_log import ActivityLog
from app.models.client import Client
from app.models.deal import Deal, DealStatus
from app.models.lead import Lead, LeadStatus
from app.models.task import Task
from app.models.user import User
from app.schemas.lead import LeadConvertRequest
from app.services import crm_service, telegram_service

logger = logging.getLogger("telegram_handler")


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


async def process_telegram_update(update: dict[str, Any], db: Session) -> dict[str, Any]:
    """Handle incoming Telegram webhook update or long-poll update."""
    # 1. Callback query (inline button clicks)
    if "callback_query" in update:
        cq = update["callback_query"]
        cq_id = cq["id"]
        cq_data = cq.get("data", "")
        msg = cq.get("message", {})
        chat_id = msg.get("chat", {}).get("id")
        message_id = msg.get("message_id")

        if cq_data.startswith("lead_progress:"):
            try:
                lead_id = int(cq_data.split(":")[1])
                lead = db.get(Lead, lead_id)
                if not lead:
                    await telegram_service.answer_callback_query(cq_id, text="Лид не найден")
                    return {"status": "not_found"}

                old_status = lead.status
                lead.status = LeadStatus.IN_PROGRESS.value
                db.add(lead)
                _record_activity(
                    db,
                    user_id=lead.owner_id,
                    entity_type="lead",
                    entity_id=lead.id,
                    action="status_changed",
                    old_value=old_status,
                    new_value=LeadStatus.IN_PROGRESS.value,
                )
                db.commit()

                await telegram_service.answer_callback_query(
                    cq_id, text="Лид переведён в статус «В работе»!"
                )
                if chat_id and message_id:
                    orig_text = msg.get("text", "")
                    new_text = (
                        f"{orig_text}\n\n" f"⚡ <b>Статус: В работе</b> (принято через Telegram)"
                    )
                    await telegram_service.edit_telegram_message(
                        chat_id=chat_id,
                        message_id=message_id,
                        text=new_text,
                        reply_markup={"inline_keyboard": []},
                    )
                return {"status": "ok", "action": "lead_in_progress", "lead_id": lead_id}
            except Exception as exc:  # noqa: BLE001
                logger.error("Error processing lead_progress: %s", exc)
                await telegram_service.answer_callback_query(cq_id, text="Ошибка обработки")
                return {"status": "error", "detail": str(exc)}

        if cq_data.startswith("lead_convert:"):
            try:
                lead_id = int(cq_data.split(":")[1])
                lead = db.get(Lead, lead_id)
                if not lead:
                    await telegram_service.answer_callback_query(cq_id, text="Лид не найден")
                    return {"status": "not_found"}

                admin_user = db.scalar(select(User).where(User.id == lead.owner_id)) or db.scalar(
                    select(User).order_by(User.id.asc())
                )
                if not admin_user:
                    await telegram_service.answer_callback_query(
                        cq_id, text="Ошибка: пользователь не найден"
                    )
                    return {"status": "error"}

                if lead.status == LeadStatus.CONVERTED.value:
                    await telegram_service.answer_callback_query(
                        cq_id, text="Лид уже сконвертирован в сделку"
                    )
                    return {"status": "already_converted"}

                deal = crm_service.convert_lead_to_deal(
                    db,
                    admin_user,
                    lead.id,
                    LeadConvertRequest(title=lead.title, amount=Decimal("0.00")),
                )
                await telegram_service.answer_callback_query(
                    cq_id, text="Лид сконвертирован в сделку!"
                )
                if chat_id and message_id:
                    orig_text = msg.get("text", "")
                    new_text = (
                        f"{orig_text}\n\n"
                        f"💼 <b>Сконвертирован в сделку #{deal.id}: {html.escape(deal.title)}</b>"
                    )
                    await telegram_service.edit_telegram_message(
                        chat_id=chat_id,
                        message_id=message_id,
                        text=new_text,
                        reply_markup={"inline_keyboard": []},
                    )
                return {"status": "ok", "action": "lead_converted", "deal_id": deal.id}
            except Exception as exc:  # noqa: BLE001
                logger.error("Error processing lead_convert: %s", exc)
                await telegram_service.answer_callback_query(cq_id, text="Ошибка конвертации")
                return {"status": "error", "detail": str(exc)}

    # 2. Text message commands
    message = update.get("message")
    if not message or not message.get("text"):
        return {"status": "ignored"}

    text = message["text"].strip()
    chat_id = str(message["chat"]["id"])

    # Command: /start or /help
    if text.startswith("/start") or text.startswith("/help"):
        welcome_msg = (
            "👋 <b>Добро пожаловать в DEV CRM Bot!</b>\n\n"
            "Интеграция CRM корпоративного уровня в стиле Битрикс24.\n\n"
            "<b>Доступные команды:</b>\n"
            "• <code>/stats</code> — Сводка и KPI (клиенты, активные лиды, выручка, задачи)\n"
            "• <code>/lead Имя | Телефон | Название заявки</code> — Быстрое создание лида\n"
            "• <code>/help</code> — Справка по возможностям\n\n"
            "<i>Бот автоматически уведомляет о новых лидах, смене стадий сделок "
            "и напоминает о просроченных задачах.</i>"
        )
        await telegram_service.send_telegram_message(welcome_msg, chat_id=chat_id)
        return {"status": "ok", "command": "help"}

    # Command: /stats
    if text.startswith("/stats"):
        total_clients = db.scalar(select(func.count(Client.id))) or 0
        active_leads = (
            db.scalar(
                select(func.count(Lead.id)).where(
                    Lead.status.in_(
                        [
                            LeadStatus.NEW.value,
                            LeadStatus.IN_PROGRESS.value,
                            LeadStatus.QUALIFIED.value,
                        ]
                    )
                )
            )
            or 0
        )
        won_revenue = db.scalar(
            select(func.coalesce(func.sum(Deal.amount), 0)).where(
                Deal.status == DealStatus.WON.value
            )
        ) or Decimal("0.00")
        overdue_tasks = (
            db.scalar(
                select(func.count(Task.id)).where(
                    Task.is_done.is_(False),
                    Task.due_date.is_not(None),
                    Task.due_date < date.today(),
                )
            )
            or 0
        )

        stats_msg = (
            "📊 <b>Сводка показателей DEV CRM:</b>\n\n"
            f"• 👥 <b>Всего клиентов:</b> {total_clients}\n"
            f"• 🎯 <b>Активных лидов:</b> {active_leads}\n"
            f"• 💰 <b>Выручка (Won):</b> ${Decimal(won_revenue):,.2f}\n"
            f"• ⚠️ <b>Просроченных задач:</b> {overdue_tasks}\n\n"
            "<i>Данные актуальны на текущий момент.</i>"
        )
        await telegram_service.send_telegram_message(stats_msg, chat_id=chat_id)
        return {"status": "ok", "command": "stats"}

    # Command: /lead Name | Phone | Title
    if text.startswith("/lead"):
        raw_payload = text[5:].strip()
        if not raw_payload:
            hint_msg = (
                "⚠️ <b>Формат команды /lead:</b>\n"
                "<code>/lead Имя Фамилия | +7 701 555 1234 | Название заявки</code>\n\n"
                "<i>Пример:</i>\n"
                "<code>/lead Асет Смагулов | +7 777 123 4567 | Внедрение CRM</code>"
            )
            await telegram_service.send_telegram_message(hint_msg, chat_id=chat_id)
            return {"status": "invalid_format"}

        parts = [p.strip() for p in raw_payload.split("|")]
        name = parts[0]
        phone = parts[1] if len(parts) > 1 else None
        lead_title = parts[2] if len(parts) > 2 else "Заявка из Telegram"

        # Determine admin/owner
        admin_user = db.scalar(select(User).order_by(User.id.asc()))
        if not admin_user:
            await telegram_service.send_telegram_message(
                "❌ Ошибка: В системе ещё нет зарегистрированных пользователей.",
                chat_id=chat_id,
            )
            return {"status": "no_users"}

        # Find or create Client
        client = None
        if phone:
            client = db.scalar(select(Client).where(Client.phone == phone))
        if not client:
            name_parts = name.split(maxsplit=1)
            first_name = name_parts[0]
            last_name = name_parts[1] if len(name_parts) > 1 else "Клиент"
            clean_email_tag = "".join(filter(str.isalnum, phone or name)).lower() or "tg"
            client = Client(
                owner_id=admin_user.id,
                first_name=first_name,
                last_name=last_name,
                phone=phone,
                email=f"tg_{clean_email_tag}@example.com",
                company="Из Telegram",
            )
            db.add(client)
            db.flush()

        lead = Lead(
            owner_id=admin_user.id,
            client_id=client.id,
            title=lead_title,
            status=LeadStatus.NEW.value,
            source="Telegram Bot",
            tags=["Telegram"],
            notes=f"Создан через Telegram бот чат {chat_id}",
        )
        db.add(lead)
        db.flush()

        _record_activity(
            db,
            user_id=admin_user.id,
            entity_type="lead",
            entity_id=lead.id,
            action="created",
            new_value=lead.status,
        )
        db.commit()
        db.refresh(lead)

        client_full_name = f"{client.first_name} {client.last_name}"
        success_msg = (
            f"✅ <b>Лид #{lead.id} успешно создан!</b>\n\n"
            f"• <b>Заявка:</b> {html.escape(lead.title)}\n"
            f"• <b>Клиент:</b> {html.escape(client_full_name)}\n"
            f"• <b>Телефон:</b> {html.escape(client.phone or 'Не указан')}\n"
            f"• <b>Статус:</b> New"
        )
        reply_markup = {
            "inline_keyboard": [
                [
                    {
                        "text": "✅ Взять в работу",
                        "callback_data": f"lead_progress:{lead.id}",
                    },
                    {
                        "text": "💼 В сделку",
                        "callback_data": f"lead_convert:{lead.id}",
                    },
                ]
            ]
        }
        await telegram_service.send_telegram_message(
            success_msg, reply_markup=reply_markup, chat_id=chat_id
        )
        return {"status": "ok", "lead_id": lead.id, "client_id": client.id}

    # Handle free-form incoming message if non-empty
    # (e.g. lead inquiry without explicit /lead command)
    if not text.startswith("/"):
        admin_user = db.scalar(select(User).order_by(User.id.asc()))
        if admin_user:
            client_tag = f"tg_{chat_id[-4:]}"
            first_name = message.get("from", {}).get("first_name", "Telegram")
            last_name = message.get("from", {}).get("last_name", "User")
            username = message.get("from", {}).get("username")
            clean_user = "".join(filter(str.isalnum, username or client_tag)).lower() or client_tag
            email = f"tg_{clean_user}@example.com"

            client = db.scalar(select(Client).where(Client.email == email))
            if not client:
                client = Client(
                    owner_id=admin_user.id,
                    first_name=first_name,
                    last_name=last_name,
                    email=email,
                    company="Telegram Inbound",
                )
                db.add(client)
                db.flush()

            lead = Lead(
                owner_id=admin_user.id,
                client_id=client.id,
                title=text[:100],
                status=LeadStatus.NEW.value,
                source="Telegram Inbound",
                tags=["Telegram"],
                notes=f"Сообщение из Telegram чата {chat_id}:\n{text}",
            )
            db.add(lead)
            db.flush()
            _record_activity(
                db,
                user_id=admin_user.id,
                entity_type="lead",
                entity_id=lead.id,
                action="created",
                new_value=lead.status,
            )
            db.commit()
            reply_markup = {
                "inline_keyboard": [
                    [
                        {"text": "✅ В работу", "callback_data": f"lead_progress:{lead.id}"},
                        {"text": "💼 В сделку", "callback_data": f"lead_convert:{lead.id}"},
                    ]
                ]
            }
            await telegram_service.send_telegram_message(
                f"📥 <b>Заявка принята и зарегистрирована как лид #{lead.id}!</b>\n\n"
                f"«{html.escape(lead.title)}»\n"
                f"Менеджер скоро свяжется с вами.",
                reply_markup=reply_markup,
                chat_id=chat_id,
            )
            return {"status": "ok", "lead_id": lead.id, "type": "inbound_lead"}

    return {"status": "unhandled_message"}
