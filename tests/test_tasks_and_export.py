import asyncio
from datetime import date
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User, UserRole
from app.services import telegram_service


def _register_and_login(
    client: TestClient,
    email: str,
    full_name: str,
    password: str = "securepass123",
) -> dict[str, str]:
    reg = client.post(
        "/api/auth/register",
        json={"email": email, "full_name": full_name, "password": password},
    )
    assert reg.status_code == 201
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_task_crud_and_toggle(client: TestClient, auth_headers: dict[str, str]) -> None:
    # 1. Create client and deal first
    client_res = client.post(
        "/api/clients",
        json={
            "first_name": "Task",
            "last_name": "Target",
            "email": "task.target@example.com",
            "company": "TaskCo",
        },
        headers=auth_headers,
    )
    assert client_res.status_code == 201
    c_id = client_res.json()["id"]

    deal_res = client.post(
        "/api/deals",
        json={"client_id": c_id, "title": "Big Contract", "amount": 10000.0, "status": "New"},
        headers=auth_headers,
    )
    assert deal_res.status_code == 201
    d_id = deal_res.json()["id"]

    # 2. Create task
    today_str = date.today().isoformat()
    task_res = client.post(
        "/api/tasks",
        json={
            "title": "Send contract",
            "due_date": today_str,
            "client_id": c_id,
            "deal_id": d_id,
        },
        headers=auth_headers,
    )
    assert task_res.status_code == 201
    task_data = task_res.json()
    task_id = task_data["id"]
    assert task_data["title"] == "Send contract"
    assert task_data["is_done"] is False
    assert task_data["client_name"] == "Task Target"
    assert task_data["deal_title"] == "Big Contract"

    # 3. List tasks
    list_res = client.get("/api/tasks", headers=auth_headers)
    assert list_res.status_code == 200
    assert any(t["id"] == task_id for t in list_res.json())

    # Filter today
    today_res = client.get("/api/tasks?filter=today", headers=auth_headers)
    assert today_res.status_code == 200
    assert any(t["id"] == task_id for t in today_res.json())

    # 4. Toggle task
    toggle_res = client.patch(f"/api/tasks/{task_id}/toggle", headers=auth_headers)
    assert toggle_res.status_code == 200
    assert toggle_res.json()["is_done"] is True

    # 5. Update task
    update_res = client.put(
        f"/api/tasks/{task_id}",
        json={"title": "Updated Task Title"},
        headers=auth_headers,
    )
    assert update_res.status_code == 200
    assert update_res.json()["title"] == "Updated Task Title"

    # 6. Delete task
    del_res = client.delete(f"/api/tasks/{task_id}", headers=auth_headers)
    assert del_res.status_code == 204

    # 7. Check 404
    get_res = client.get(f"/api/tasks/{task_id}", headers=auth_headers)
    assert get_res.status_code == 404


def test_task_rbac(client: TestClient, db_session: Session) -> None:
    u1_headers = _register_and_login(client, "task_user1@example.com", "Task User 1")
    u2_headers = _register_and_login(client, "task_user2@example.com", "Task User 2")
    admin_headers = _register_and_login(client, "task_admin@example.com", "Task Admin")

    admin = db_session.scalar(select(User).where(User.email == "task_admin@example.com"))
    assert admin is not None
    admin.role = UserRole.ADMIN.value
    db_session.commit()

    # User 1 creates task
    task_res = client.post(
        "/api/tasks",
        json={"title": "Confidential Task 1"},
        headers=u1_headers,
    )
    assert task_res.status_code == 201
    task_id = task_res.json()["id"]

    # User 2 cannot access it
    u2_get = client.get(f"/api/tasks/{task_id}", headers=u2_headers)
    assert u2_get.status_code == 403

    u2_list = client.get("/api/tasks", headers=u2_headers)
    assert not any(t["id"] == task_id for t in u2_list.json())

    # Admin can access it
    adm_get = client.get(f"/api/tasks/{task_id}", headers=admin_headers)
    assert adm_get.status_code == 200
    assert adm_get.json()["id"] == task_id

    adm_list = client.get("/api/tasks", headers=admin_headers)
    assert any(t["id"] == task_id for t in adm_list.json())


def test_csv_exports(client: TestClient, auth_headers: dict[str, str]) -> None:
    # 1. Clients CSV
    client_res = client.get("/api/clients/export", headers=auth_headers)
    assert client_res.status_code == 200
    assert "text/csv" in client_res.headers["content-type"]
    text = client_res.content.decode("utf-8-sig")
    assert "ID,Имя,Фамилия,Email,Телефон,Компания,Создан" in text

    # 2. Leads CSV
    lead_res = client.get("/api/leads/export", headers=auth_headers)
    assert lead_res.status_code == 200
    assert "text/csv" in lead_res.headers["content-type"]
    text = lead_res.content.decode("utf-8-sig")
    assert "ID,Название,ID Клиента,Статус,Источник,Создан" in text

    # 3. Deals CSV
    deal_res = client.get("/api/deals/export", headers=auth_headers)
    assert deal_res.status_code == 200
    assert "text/csv" in deal_res.headers["content-type"]
    text = deal_res.content.decode("utf-8-sig")
    assert "ID,Название,ID Клиента,Сумма,Статус,Создан" in text

    # 4. Tasks CSV
    task_res = client.get("/api/tasks/export", headers=auth_headers)
    assert task_res.status_code == 200
    assert "text/csv" in task_res.headers["content-type"]
    text = task_res.content.decode("utf-8-sig")
    assert "ID,Заголовок,Срок,Выполнено,Клиент,Сделка,Создано" in text


def test_telegram_service_safe_and_mocked() -> None:
    # Run coroutines synchronously with unconfigured settings
    with patch("app.services.telegram_service.get_settings") as mock_unconf:
        mock_unconf.return_value.telegram_bot_token = None
        mock_unconf.return_value.tg_bot_token = None
        mock_unconf.return_value.telegram_chat_id = None
        mock_unconf.return_value.tg_chat_id = None
        res = asyncio.run(telegram_service.send_telegram_message("Test message"))
        assert res is False

    with patch("app.services.telegram_service.send_telegram_message", new_callable=AsyncMock):
        asyncio.run(telegram_service.notify_new_lead("Lead Title", "Client Name", "Web", "Manager"))
        asyncio.run(
            telegram_service.notify_deal_won("Deal Title", "5000", "Client Name", "Manager")
        )

    # With mocked HTTP client
    with (
        patch("app.services.telegram_service.get_settings") as mock_settings,
        patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post,
    ):
        mock_settings.return_value.telegram_bot_token = "123456:dummytoken"
        mock_settings.return_value.telegram_chat_id = "-100123456"
        mock_settings.return_value.tg_bot_token = "123456:dummytoken"
        mock_settings.return_value.tg_chat_id = "-100123456"
        mock_post.return_value.status_code = 200

        ok = asyncio.run(telegram_service.send_telegram_message("Hello"))
        assert ok is True


def test_tasks_page_render(client: TestClient) -> None:
    res = client.get("/tasks")
    assert res.status_code == 200
    assert "DEV CRM" in res.text
