from datetime import date, timedelta
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.lead import Lead


def test_stage_validation_won_and_lost(client: TestClient, auth_headers: dict[str, str]) -> None:
    # 1. Create client
    c_res = client.post(
        "/api/clients",
        json={"first_name": "Test", "last_name": "Client", "email": "tc@example.com"},
        headers=auth_headers,
    )
    client_id = c_res.json()["id"]

    # 2. Create deal with amount 0
    d_res = client.post(
        "/api/deals",
        json={
            "title": "Zero Amount Deal",
            "client_id": client_id,
            "amount": 0.0,
            "status": "New",
        },
        headers=auth_headers,
    )
    assert d_res.status_code == 201
    deal_id = d_res.json()["id"]

    # Try moving to Won with amount 0 -> Expect 422
    fail_won = client.patch(
        f"/api/deals/{deal_id}",
        json={"status": "Won"},
        headers=auth_headers,
    )
    assert fail_won.status_code == 422
    assert "Deal amount must be greater than 0" in fail_won.json()["detail"]

    # Moving to Won with amount > 0 -> Expect 200
    with patch("app.services.telegram_service.send_telegram_message", new_callable=AsyncMock):
        ok_won = client.patch(
            f"/api/deals/{deal_id}",
            json={"status": "Won", "amount": 1500.0},
            headers=auth_headers,
        )
        assert ok_won.status_code == 200
        assert ok_won.json()["status"] == "Won"
        assert float(ok_won.json()["amount"]) == 1500.0

    # 3. Try moving deal to Lost without reject_reason -> Expect 422
    d2_res = client.post(
        "/api/deals",
        json={
            "title": "Another Deal",
            "client_id": client_id,
            "amount": 500.0,
            "status": "New",
        },
        headers=auth_headers,
    )
    d2_id = d2_res.json()["id"]

    fail_lost = client.patch(
        f"/api/deals/{d2_id}",
        json={"status": "Lost"},
        headers=auth_headers,
    )
    assert fail_lost.status_code == 422
    assert "Reject reason is required" in fail_lost.json()["detail"]

    # Moving to Lost with reject_reason -> Expect 200
    with patch("app.services.telegram_service.send_telegram_message", new_callable=AsyncMock):
        ok_lost = client.patch(
            f"/api/deals/{d2_id}",
            json={"status": "Lost", "reject_reason": "Клиент выбрал конкурентов"},
            headers=auth_headers,
        )
        assert ok_lost.status_code == 200
        assert ok_lost.json()["status"] == "Lost"
        assert ok_lost.json()["reject_reason"] == "Клиент выбрал конкурентов"

    # 4. Lead rejection validation
    l_res = client.post(
        "/api/leads",
        json={"title": "Test Lead", "client_id": client_id, "status": "New"},
        headers=auth_headers,
    )
    lead_id = l_res.json()["id"]

    fail_reject = client.patch(
        f"/api/leads/{lead_id}",
        json={"status": "Rejected"},
        headers=auth_headers,
    )
    assert fail_reject.status_code == 422

    ok_reject = client.patch(
        f"/api/leads/{lead_id}",
        json={"status": "Rejected", "reject_reason": "Нецелевой запрос"},
        headers=auth_headers,
    )
    assert ok_reject.status_code == 200
    assert ok_reject.json()["status"] == "Rejected"
    assert ok_reject.json()["reject_reason"] == "Нецелевой запрос"


def test_automation_rules_on_deal_status_change(
    client: TestClient,
    auth_headers: dict[str, str],
    db_session: Session,
) -> None:
    c_res = client.post(
        "/api/clients",
        json={"first_name": "Auto", "last_name": "Client", "email": "auto@example.com"},
        headers=auth_headers,
    )
    client_id = c_res.json()["id"]

    d_res = client.post(
        "/api/deals",
        json={
            "title": "Automation Deal",
            "client_id": client_id,
            "amount": 5000.0,
            "status": "New",
        },
        headers=auth_headers,
    )
    deal_id = d_res.json()["id"]

    with patch("app.services.telegram_service.send_telegram_message", new_callable=AsyncMock):
        # 1. Change to In Progress -> Should create auto-task (+1 day)
        res_prog = client.patch(
            f"/api/deals/{deal_id}",
            json={"status": "In Progress"},
            headers=auth_headers,
        )
        assert res_prog.status_code == 200

        # Check tasks for this deal
        tasks_res = client.get(f"/api/tasks?deal_id={deal_id}", headers=auth_headers)
        tasks = tasks_res.json()
        assert len(tasks) == 1
        assert "Связаться по договору: Automation Deal" in tasks[0]["title"]
        expected_due = (date.today() + timedelta(days=1)).isoformat()
        assert tasks[0]["due_date"] == expected_due

        # Check history has automation_triggered
        hist_res = client.get(f"/api/history/deal/{deal_id}", headers=auth_headers)
        hist = hist_res.json()
        actions = [h["action"] for h in hist]
        assert "automation_triggered" in actions

        # 2. Change to Won -> Should create auto-task (today)
        res_won = client.patch(
            f"/api/deals/{deal_id}",
            json={"status": "Won"},
            headers=auth_headers,
        )
        assert res_won.status_code == 200

        tasks_res2 = client.get(f"/api/tasks?deal_id={deal_id}", headers=auth_headers)
        tasks2 = tasks_res2.json()
        assert len(tasks2) == 2
        titles = [t["title"] for t in tasks2]
        assert any("Выставить счёт и закрывающие документы" in t for t in titles)


def test_comments_api(client: TestClient, auth_headers: dict[str, str]) -> None:
    c_res = client.post(
        "/api/clients",
        json={"first_name": "Comment", "last_name": "Target", "email": "ct@example.com"},
        headers=auth_headers,
    )
    client_id = c_res.json()["id"]

    # Post comment
    comm_res = client.post(
        f"/api/client/{client_id}/comments",
        json={"text": "First manual note about client"},
        headers=auth_headers,
    )
    assert comm_res.status_code == 201
    assert comm_res.json()["text"] == "First manual note about client"
    assert comm_res.json()["entity_type"] == "client"

    # Get comments
    get_res = client.get(f"/api/client/{client_id}/comments", headers=auth_headers)
    assert get_res.status_code == 200
    assert len(get_res.json()) == 1

    # Empty comment -> Expect 422
    fail_comm = client.post(
        f"/api/client/{client_id}/comments",
        json={"text": "   "},
        headers=auth_headers,
    )
    assert fail_comm.status_code == 422


def test_lead_conversion_tags_and_comments_carryover(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    c_res = client.post(
        "/api/clients",
        json={"first_name": "Convert", "last_name": "Test", "email": "conv@example.com"},
        headers=auth_headers,
    )
    client_id = c_res.json()["id"]

    # Create lead with tags
    l_res = client.post(
        "/api/leads",
        json={
            "title": "VIP Lead with Tags",
            "client_id": client_id,
            "status": "Qualified",
            "tags": ["VIP", "Интеграции"],
            "notes": "Important customer notes",
        },
        headers=auth_headers,
    )
    lead_id = l_res.json()["id"]

    # Add comments to lead
    client.post(
        f"/api/lead/{lead_id}/comments",
        json={"text": "Lead discussion notes"},
        headers=auth_headers,
    )

    # Convert to deal
    conv_res = client.post(
        f"/api/leads/{lead_id}/convert",
        json={"title": "VIP Deal Converted", "amount": 25000.0},
        headers=auth_headers,
    )
    assert conv_res.status_code == 201
    deal = conv_res.json()
    assert deal["title"] == "VIP Deal Converted"
    assert "VIP" in deal["tags"]
    assert "Интеграции" in deal["tags"]
    assert deal["notes"] == "Important customer notes"

    # Check deal received copied comments
    deal_comments = client.get(f"/api/deal/{deal['id']}/comments", headers=auth_headers).json()
    assert len(deal_comments) >= 1
    assert any("Lead discussion notes" in c["text"] for c in deal_comments)


def test_tags_filtering_and_sorting(client: TestClient, auth_headers: dict[str, str]) -> None:
    c_res = client.post(
        "/api/clients",
        json={"first_name": "Alpha", "last_name": "Client", "email": "alpha@example.com"},
        headers=auth_headers,
    )
    client_id = c_res.json()["id"]

    # Create deals with different tags and amounts
    client.post(
        "/api/deals",
        json={
            "title": "Low Deal",
            "client_id": client_id,
            "amount": 100.0,
            "tags": ["Сайты"],
        },
        headers=auth_headers,
    )
    client.post(
        "/api/deals",
        json={
            "title": "High Deal",
            "client_id": client_id,
            "amount": 9000.0,
            "tags": ["VIP", "Интеграции"],
        },
        headers=auth_headers,
    )

    # Filter by tag VIP
    res_vip = client.get("/api/deals?tag=VIP", headers=auth_headers)
    assert res_vip.status_code == 200
    vip_deals = res_vip.json()
    assert all("VIP" in d["tags"] for d in vip_deals)

    # Sort by amount desc
    res_sorted = client.get("/api/deals?sort_by=amount&order=desc", headers=auth_headers)
    assert res_sorted.status_code == 200
    deals = res_sorted.json()
    amounts = [float(d["amount"]) for d in deals]
    assert amounts == sorted(amounts, reverse=True)


def test_dashboard_extended_stats(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    res = client.get("/api/dashboard/stats", headers=auth_headers)
    assert res.status_code == 200
    stats = res.json()

    assert "overdue_tasks_count" in stats
    assert "deals_without_tasks" in stats
    assert "deals_without_tasks_count" in stats
    assert "stale_leads" in stats
    assert "stale_leads_count" in stats
    assert "funnel_conversion" in stats
    assert "deal_win_rate" in stats["funnel_conversion"]
    assert "lead_to_deal_rate" in stats["funnel_conversion"]


def test_telegram_webhook_and_commands(
    client: TestClient, auth_headers: dict[str, str], db_session: Session
) -> None:
    tg_send = "app.services.telegram_service.send_telegram_message"
    tg_edit = "app.services.telegram_service.edit_telegram_message"
    tg_cq = "app.services.telegram_service.answer_callback_query"

    with (
        patch(tg_send, new_callable=AsyncMock) as mock_send,
        patch(tg_edit, new_callable=AsyncMock) as mock_edit,
        patch(tg_cq, new_callable=AsyncMock) as mock_cq,
    ):
        mock_send.return_value = True
        mock_edit.return_value = True
        mock_cq.return_value = True

        # 1. /help or /start command
        update_start = {
            "update_id": 1001,
            "message": {
                "message_id": 10,
                "chat": {"id": 12345678},
                "text": "/help",
            },
        }
        res_start = client.post("/api/webhooks/telegram", json=update_start)
        assert res_start.status_code == 200
        assert res_start.json()["status"] == "ok"
        mock_send.assert_called()

        # 2. /stats command
        update_stats = {
            "update_id": 1002,
            "message": {
                "message_id": 11,
                "chat": {"id": 12345678},
                "text": "/stats",
            },
        }
        res_stats = client.post("/api/webhooks/telegram", json=update_stats)
        assert res_stats.status_code == 200
        assert res_stats.json()["status"] == "ok"

        # 3. /lead command: create new lead
        update_lead = {
            "update_id": 1003,
            "message": {
                "message_id": 12,
                "chat": {"id": 12345678},
                "text": "/lead Болат Жумабаев | +7 701 999 8877 | Мобильное приложение",
            },
        }
        res_lead = client.post("/api/webhooks/telegram", json=update_lead)
        assert res_lead.status_code == 200
        created_lead_id = res_lead.json()["lead_id"]
        assert created_lead_id is not None

        # Verify created lead exists in DB
        lead_db = db_session.get(Lead, created_lead_id)
        assert lead_db is not None
        assert lead_db.title == "Мобильное приложение"
        assert lead_db.status == "New"

        # 4. Callback query: lead_progress
        cq_update = {
            "update_id": 1004,
            "callback_query": {
                "id": "cq_999",
                "data": f"lead_progress:{created_lead_id}",
                "message": {
                    "message_id": 12,
                    "chat": {"id": 12345678},
                    "text": "Initial lead notification text",
                },
            },
        }
        res_cq = client.post("/api/webhooks/telegram", json=cq_update)
        assert res_cq.status_code == 200
        assert res_cq.json()["action"] == "lead_in_progress"

        db_session.refresh(lead_db)
        assert lead_db.status == "In Progress"

        # 5. Callback query: lead_convert
        cq_convert = {
            "update_id": 1005,
            "callback_query": {
                "id": "cq_1000",
                "data": f"lead_convert:{created_lead_id}",
                "message": {
                    "message_id": 12,
                    "chat": {"id": 12345678},
                    "text": "Initial lead text",
                },
            },
        }
        res_conv = client.post("/api/webhooks/telegram", json=cq_convert)
        assert res_conv.status_code == 200
        assert res_conv.json()["action"] == "lead_converted"

        db_session.refresh(lead_db)
        assert lead_db.status == "Converted"

        # 6. Notify overdue endpoint
        res_overdue = client.post(
            "/api/telegram/notify-overdue",
            headers=auth_headers,
        )
        assert res_overdue.status_code == 200
        assert "count" in res_overdue.json()
