import asyncio
from datetime import date
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.lead import Lead
from app.models.user import User, UserRole
from app.services.telegram_handler import process_telegram_update


def test_e2e_scenario_1_sales_cycle_robots_and_analytics(client: TestClient, db_session: Session):
    """
    Scenario 1: Full Sales Cycle + Automation Rules + History + Analytics:
    1. Register/authenticate as admin and verify JWT.
    2. Create client -> create lead with tags -> add manual comment.
    3. Convert lead to deal -> verify tags/notes transfer and comment linking.
    4. Move deal to 'In Progress' -> verify automation robot creates task +1 day and logs activity.
    5. Move deal to 'Won' with amount validation -> verify revenue recalculation on Dashboard.
    6. Verify CSV export of deals.
    """
    reg_resp = client.post(
        "/api/auth/register",
        json={
            "email": "admin_e2e@example.com",
            "password": "password123",
            "full_name": "Admin CRM",
        },
    )
    assert reg_resp.status_code == 201
    admin_id = reg_resp.json()["id"]

    # Promote to admin in DB
    admin_user = db_session.get(User, admin_id)
    assert admin_user is not None
    admin_user.role = UserRole.ADMIN.value
    db_session.add(admin_user)
    db_session.commit()

    # 1. Login check
    login_resp = client.post(
        "/api/auth/login",
        json={"email": "admin_e2e@example.com", "password": "password123"},
    )
    assert login_resp.status_code == 200
    token_data = login_resp.json()
    assert "access_token" in token_data
    admin_token = token_data["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    with patch(
        "app.services.telegram_service.send_telegram_message", new_callable=AsyncMock
    ) as mock_tg:
        mock_tg.return_value = True

        # 2. Create client
        client_resp = client.post(
            "/api/clients",
            json={
                "first_name": "Бауржан",
                "last_name": "Ибраев",
                "email": "b.ibrayev@example.kz",
                "phone": "+7 701 777 9900",
                "company": "Astana Digital",
            },
            headers=admin_headers,
        )
        assert client_resp.status_code == 201
        client_data = client_resp.json()
        client_id = client_data["id"]

        # Create lead with tags
        lead_resp = client.post(
            "/api/leads",
            json={
                "client_id": client_id,
                "title": "Внедрение ERP системы",
                "source": "Website",
                "status": "New",
                "tags": ["VIP", "Срочно"],
                "notes": "Клиент просил связаться до конца недели.",
            },
            headers=admin_headers,
        )
        assert lead_resp.status_code == 201
        lead_data = lead_resp.json()
        lead_id = lead_data["id"]
        assert lead_data["tags"] == ["VIP", "Срочно"]

        # Add manual comment to lead
        comment_resp = client.post(
            f"/api/leads/{lead_id}/comments",
            json={"text": "Первичный звонок проведён, ТЗ отправлено на согласование."},
            headers=admin_headers,
        )
        assert comment_resp.status_code == 201
        comment_data = comment_resp.json()
        assert comment_data["text"] == "Первичный звонок проведён, ТЗ отправлено на согласование."

        # Verify comment retrieval
        get_comments_resp = client.get(
            f"/api/leads/{lead_id}/comments",
            headers=admin_headers,
        )
        assert get_comments_resp.status_code == 200
        comments_list = get_comments_resp.json()
        assert len(comments_list) == 1

        # 3. Convert lead to deal
        convert_resp = client.post(
            f"/api/leads/{lead_id}/convert",
            json={
                "title": "ERP Внедрение: Astana Digital",
                "amount": 50000.00,
            },
            headers=admin_headers,
        )
        assert convert_resp.status_code == 201
        deal_data = convert_resp.json()
        deal_id = deal_data["id"]
        assert float(deal_data["amount"]) == 50000.00
        assert deal_data["status"] == "New"
        assert deal_data["tags"] == ["VIP", "Срочно"]
        assert "Клиент просил связаться до конца недели." in deal_data["notes"]

        # Verify lead is marked converted
        get_lead_resp = client.get(f"/api/leads/{lead_id}", headers=admin_headers)
        assert get_lead_resp.json()["status"] == "Converted"

        # 4. Move deal to In Progress -> Automation trigger
        update_deal_resp = client.patch(
            f"/api/deals/{deal_id}",
            json={"status": "In Progress"},
            headers=admin_headers,
        )
        assert update_deal_resp.status_code == 200
        assert update_deal_resp.json()["status"] == "In Progress"

        # Check automation task was created
        tasks_resp = client.get(f"/api/tasks?deal_id={deal_id}", headers=admin_headers)
        assert tasks_resp.status_code == 200
        tasks_list = tasks_resp.json()
        auto_task = next((t for t in tasks_list if t.get("deal_id") == deal_id), None)
        assert auto_task is not None
        assert "Связаться по договору" in auto_task["title"]
        assert auto_task["due_date"] is not None

        # Check activity log for deal
        history_resp = client.get(f"/api/history/deal/{deal_id}", headers=admin_headers)
        assert history_resp.status_code == 200
        history_logs = history_resp.json()
        actions = [item["action"] for item in history_logs]
        assert "status_changed" in actions
        assert "automation_triggered" in actions

        # 5. Move deal to Won with amount > 0
        win_deal_resp = client.patch(
            f"/api/deals/{deal_id}",
            json={"status": "Won"},
            headers=admin_headers,
        )
        assert win_deal_resp.status_code == 200
        assert win_deal_resp.json()["status"] == "Won"

        # Check that closing task was generated
        tasks_resp2 = client.get(f"/api/tasks?deal_id={deal_id}", headers=admin_headers)
        tasks_list2 = tasks_resp2.json()
        closing_task = next(
            (
                t
                for t in tasks_list2
                if t.get("deal_id") == deal_id and "Выставить счёт" in t["title"]
            ),
            None,
        )
        assert closing_task is not None

        # Verify Dashboard stats reflection
        stats_resp = client.get("/api/dashboard/stats", headers=admin_headers)
        assert stats_resp.status_code == 200
        stats = stats_resp.json()
        assert stats["total_clients"] == 1
        assert stats["total_leads"] == 1
        assert stats["won_deals"] == 1
        assert float(stats["total_revenue"]) == 50000.00

        # 6. Check CSV export
        export_resp = client.get("/api/deals/export", headers=admin_headers)
        assert export_resp.status_code == 200
        csv_content = export_resp.text
        assert "ERP Внедрение: Astana Digital" in csv_content
        assert "50000.00" in csv_content


def test_e2e_scenario_2_rbac_stage_validation_and_telegram(client: TestClient, db_session: Session):
    """
    Scenario 2: RBAC Data Isolation + Stage Validation Negative Cases + Telegram Bot:
    1. Register manager user -> verify data isolation (manager cannot see admin's deals/clients).
    2. Test stage validations:
       - Transition deal to Won with amount <= 0 -> HTTP 422.
       - Transition deal to Lost without reject_reason -> HTTP 422.
       - Transition lead to Rejected without reject_reason -> HTTP 422.
    3. Tag filtering, sorting, and task toggle.
    4. Telegram bot integration:
       - /stats command returns formatted markdown KPI.
       - /lead command creates client + lead in DB.
       - Free-form inbound message registers a lead.
       - callback_query advances lead to In Progress.
    """
    # Create Admin
    admin_reg = client.post(
        "/api/auth/register",
        json={
            "email": "admin_rbac@example.com",
            "password": "adminpassword123",
            "full_name": "Admin RBAC",
        },
    )
    admin_id = admin_reg.json()["id"]
    admin_user = db_session.get(User, admin_id)
    assert admin_user is not None
    admin_user.role = UserRole.ADMIN.value
    db_session.add(admin_user)
    db_session.commit()

    admin_login = client.post(
        "/api/auth/login",
        json={"email": "admin_rbac@example.com", "password": "adminpassword123"},
    )
    admin_token = admin_login.json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # Create a client and deal belonging to admin
    admin_client_resp = client.post(
        "/api/clients",
        json={
            "first_name": "Олжас",
            "last_name": "Сулейменов",
            "email": "o.suleimenov@example.kz",
            "company": "CorpKZ",
        },
        headers=admin_headers,
    )
    assert admin_client_resp.status_code == 201
    admin_client_id = admin_client_resp.json()["id"]

    admin_deal_resp = client.post(
        "/api/deals",
        json={
            "client_id": admin_client_id,
            "title": "Admin Confidential Deal",
            "amount": 10000.00,
            "status": "New",
            "tags": ["VIP"],
        },
        headers=admin_headers,
    )
    assert admin_deal_resp.status_code == 201
    admin_deal_id = admin_deal_resp.json()["id"]

    # 1. Register manager user
    mgr_reg = client.post(
        "/api/auth/register",
        json={
            "email": "manager_e2e@example.com",
            "password": "managerpassword123",
            "full_name": "Марат Менеджеров",
        },
    )
    assert mgr_reg.status_code == 201
    mgr_login = client.post(
        "/api/auth/login",
        json={"email": "manager_e2e@example.com", "password": "managerpassword123"},
    )
    manager_token = mgr_login.json()["access_token"]
    manager_headers = {"Authorization": f"Bearer {manager_token}"}

    # Manager creates their own client and deal
    mgr_client_resp = client.post(
        "/api/clients",
        json={
            "first_name": "Карина",
            "last_name": "Алиева",
            "email": "karina@example.io",
            "company": "Startup IO",
        },
        headers=manager_headers,
    )
    assert mgr_client_resp.status_code == 201
    mgr_client_id = mgr_client_resp.json()["id"]

    mgr_deal_resp = client.post(
        "/api/deals",
        json={
            "client_id": mgr_client_id,
            "title": "Startup Package",
            "amount": 5000.00,
            "status": "New",
            "tags": ["Интеграции"],
        },
        headers=manager_headers,
    )
    assert mgr_deal_resp.status_code == 201
    mgr_deal_id = mgr_deal_resp.json()["id"]

    # Test RBAC Isolation: Manager only sees their own deals and clients
    mgr_deals_list = client.get("/api/deals", headers=manager_headers).json()
    assert len(mgr_deals_list) == 1
    assert mgr_deals_list[0]["id"] == mgr_deal_id

    mgr_clients_list = client.get("/api/clients", headers=manager_headers).json()
    assert len(mgr_clients_list) == 1
    assert mgr_clients_list[0]["id"] == mgr_client_id

    # Admin sees everything (both admin's and manager's items)
    admin_deals_list = client.get("/api/deals", headers=admin_headers).json()
    assert len(admin_deals_list) == 2

    # 2. Negative stage validations
    # Deal: Won with 0 amount -> 422
    zero_deal_resp = client.post(
        "/api/deals",
        json={
            "client_id": mgr_client_id,
            "title": "Zero Amount Deal",
            "amount": 0.00,
            "status": "New",
        },
        headers=manager_headers,
    )
    assert zero_deal_resp.status_code == 201
    zero_deal_id = zero_deal_resp.json()["id"]

    fail_won_resp = client.patch(
        f"/api/deals/{zero_deal_id}",
        json={"status": "Won"},
        headers=manager_headers,
    )
    assert fail_won_resp.status_code == 422
    assert "Deal amount must be greater than 0" in fail_won_resp.json()["detail"]

    # Deal: Lost without reject_reason -> 422
    fail_lost_resp = client.patch(
        f"/api/deals/{mgr_deal_id}",
        json={"status": "Lost"},
        headers=manager_headers,
    )
    assert fail_lost_resp.status_code == 422
    assert "Reject reason is required" in fail_lost_resp.json()["detail"]

    # Deal: Lost with reject_reason -> 200
    with patch("app.services.telegram_service.send_telegram_message", new_callable=AsyncMock):
        ok_lost_resp = client.patch(
            f"/api/deals/{mgr_deal_id}",
            json={"status": "Lost", "reject_reason": "Бюджет заморожен до Q4"},
            headers=manager_headers,
        )
        assert ok_lost_resp.status_code == 200
        assert ok_lost_resp.json()["reject_reason"] == "Бюджет заморожен до Q4"

    # Lead: Rejected without reject_reason -> 422
    lead_resp = client.post(
        "/api/leads",
        json={
            "client_id": mgr_client_id,
            "title": "Lead for Rejection Test",
            "status": "New",
        },
        headers=manager_headers,
    )
    assert lead_resp.status_code == 201
    lead_rej_id = lead_resp.json()["id"]

    fail_lead_rej = client.patch(
        f"/api/leads/{lead_rej_id}",
        json={"status": "Rejected"},
        headers=manager_headers,
    )
    assert fail_lead_rej.status_code == 422
    assert "Reject reason is required" in fail_lead_rej.json()["detail"]

    # 3. Tag filtering and task toggle
    filter_tag_resp = client.get("/api/deals?tag=VIP", headers=admin_headers)
    assert filter_tag_resp.status_code == 200
    assert len(filter_tag_resp.json()) == 1
    assert filter_tag_resp.json()[0]["id"] == admin_deal_id

    # Task toggle
    task_create_resp = client.post(
        "/api/tasks",
        json={
            "title": "Подготовить договор",
            "deal_id": admin_deal_id,
            "due_date": date.today().isoformat(),
        },
        headers=admin_headers,
    )
    assert task_create_resp.status_code == 201
    task_id = task_create_resp.json()["id"]
    assert task_create_resp.json()["is_done"] is False

    toggle_task_resp = client.patch(
        f"/api/tasks/{task_id}/toggle",
        headers=admin_headers,
    )
    assert toggle_task_resp.status_code == 200
    assert toggle_task_resp.json()["is_done"] is True

    # 4. Telegram bot integration tests
    with (
        patch(
            "app.services.telegram_service.send_telegram_message", new_callable=AsyncMock
        ) as mock_send,
        patch(
            "app.services.telegram_service.answer_callback_query", new_callable=AsyncMock
        ) as mock_answer,
        patch(
            "app.services.telegram_service.edit_telegram_message", new_callable=AsyncMock
        ) as mock_edit,
    ):
        mock_send.return_value = True
        mock_answer.return_value = True
        mock_edit.return_value = True

        # Test /stats command
        stats_update = {
            "update_id": 1001,
            "message": {
                "message_id": 501,
                "chat": {"id": 999888, "type": "private"},
                "from": {"id": 999888, "first_name": "Test", "username": "testuser"},
                "text": "/stats",
            },
        }
        res_stats = asyncio.run(process_telegram_update(stats_update, db_session))
        assert res_stats["status"] == "ok"
        assert res_stats["command"] == "stats"
        mock_send.assert_called()

        # Test /lead command with pipe syntax
        lead_update = {
            "update_id": 1002,
            "message": {
                "message_id": 502,
                "chat": {"id": 999888, "type": "private"},
                "from": {"id": 999888, "first_name": "Test", "username": "testuser"},
                "text": "/lead Дамир Сагитов | +7 777 000 1122 | Поставка оборудования",
            },
        }
        res_lead = asyncio.run(process_telegram_update(lead_update, db_session))
        assert res_lead["status"] == "ok"
        created_lead_id = res_lead["lead_id"]
        created_lead = db_session.get(Lead, created_lead_id)
        assert created_lead is not None
        assert created_lead.title == "Поставка оборудования"
        assert created_lead.client.phone == "+7 777 000 1122"

        # Test callback_query: lead_progress
        cq_update = {
            "update_id": 1003,
            "callback_query": {
                "id": "cq_12345",
                "from": {"id": 999888},
                "message": {
                    "message_id": 503,
                    "chat": {"id": 999888},
                    "text": "Заявка: Поставка оборудования",
                },
                "data": f"lead_progress:{created_lead_id}",
            },
        }
        res_cq = asyncio.run(process_telegram_update(cq_update, db_session))
        assert res_cq["status"] == "ok"
        db_session.refresh(created_lead)
        assert created_lead.status == "In Progress"

        # Test inbound free-form message
        free_update = {
            "update_id": 1004,
            "message": {
                "message_id": 504,
                "chat": {"id": 999888, "type": "private"},
                "from": {"id": 999888, "first_name": "Жандос", "username": "zhandos_kz"},
                "text": "Здравствуйте, интересует разработка веб-сервиса под ключ",
            },
        }
        res_free = asyncio.run(process_telegram_update(free_update, db_session))
        assert res_free["status"] == "ok"
        free_lead_id = res_free["lead_id"]
        free_lead = db_session.get(Lead, free_lead_id)
        assert free_lead is not None
        assert "разработка веб-сервиса" in free_lead.title
