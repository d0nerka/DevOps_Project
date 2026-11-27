from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User, UserRole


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


def test_rbac_admin_vs_manager_visibility(client: TestClient, db_session: Session) -> None:
    """Admins see all CRM entities; managers only see their own."""
    m1_headers = _register_and_login(client, "manager1@example.com", "Manager One")
    m2_headers = _register_and_login(client, "manager2@example.com", "Manager Two")
    admin_headers = _register_and_login(client, "boss@example.com", "Big Boss")

    # Promote boss@example.com to admin
    admin_user = db_session.scalar(select(User).where(User.email == "boss@example.com"))
    assert admin_user is not None
    admin_user.role = UserRole.ADMIN.value
    db_session.commit()

    # Verify /api/auth/me exposes role
    me_admin = client.get("/api/auth/me", headers=admin_headers)
    assert me_admin.status_code == 200
    assert me_admin.json()["role"] == "admin"

    me_m1 = client.get("/api/auth/me", headers=m1_headers)
    assert me_m1.status_code == 200
    assert me_m1.json()["role"] == "manager"

    # Manager 1 creates a client, lead, and deal
    c1 = client.post(
        "/api/clients",
        json={
            "first_name": "Alpha",
            "last_name": "Client",
            "email": "alpha@corp.io",
            "company": "Alpha Corp",
        },
        headers=m1_headers,
    ).json()
    l1 = client.post(
        "/api/leads",
        json={"client_id": c1["id"], "title": "Alpha Lead", "status": "New"},
        headers=m1_headers,
    ).json()
    d1 = client.post(
        "/api/deals",
        json={"client_id": c1["id"], "title": "Alpha Deal", "amount": 5000, "status": "Won"},
        headers=m1_headers,
    ).json()

    # Manager 2 creates their own client
    client.post(
        "/api/clients",
        json={
            "first_name": "Beta",
            "last_name": "Client",
            "email": "beta@corp.io",
            "company": "Beta Corp",
        },
        headers=m2_headers,
    )

    # Manager 2 only sees their own client and cannot access Manager 1's records
    assert len(client.get("/api/clients", headers=m2_headers).json()) == 1
    assert len(client.get("/api/leads", headers=m2_headers).json()) == 0
    assert len(client.get("/api/deals", headers=m2_headers).json()) == 0
    assert client.get(f"/api/clients/{c1['id']}", headers=m2_headers).status_code == 404
    assert client.get(f"/api/leads/{l1['id']}", headers=m2_headers).status_code == 404
    assert client.get(f"/api/deals/{d1['id']}", headers=m2_headers).status_code == 404
    assert client.get(f"/api/lead/{l1['id']}/history", headers=m2_headers).status_code == 404

    # Admin sees all records across both managers and aggregated dashboard stats
    assert len(client.get("/api/clients", headers=admin_headers).json()) == 2
    assert len(client.get("/api/leads", headers=admin_headers).json()) == 1
    assert len(client.get("/api/deals", headers=admin_headers).json()) == 1
    assert client.get(f"/api/clients/{c1['id']}", headers=admin_headers).status_code == 200
    assert client.get(f"/api/lead/{l1['id']}/history", headers=admin_headers).status_code == 200

    stats = client.get("/api/dashboard/stats", headers=admin_headers).json()
    assert stats["total_clients"] == 2
    assert stats["total_leads"] == 1
    assert stats["won_deals"] == 1
    assert float(stats["total_revenue"]) == 5000.0


def test_lead_conversion_atomic_and_idempotency(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """Converting a lead atomically updates lead status and creates a linked deal."""
    c_res = client.post(
        "/api/clients",
        json={"first_name": "Elena", "last_name": "Sokolova", "email": "elena@cloud.io"},
        headers=auth_headers,
    )
    client_id = c_res.json()["id"]

    l_res = client.post(
        "/api/leads",
        json={
            "client_id": client_id,
            "title": "Cloud Migration",
            "status": "Qualified",
            "source": "Referral",
        },
        headers=auth_headers,
    )
    lead_id = l_res.json()["id"]

    conv_res = client.post(
        f"/api/leads/{lead_id}/convert",
        json={"title": "Cloud Migration Annual Contract", "amount": 24500.50},
        headers=auth_headers,
    )
    assert conv_res.status_code == 201
    deal = conv_res.json()
    assert deal["client_id"] == client_id
    assert deal["lead_id"] == lead_id
    assert deal["title"] == "Cloud Migration Annual Contract"
    assert float(deal["amount"]) == 24500.50
    assert deal["status"] == "New"

    # Lead status must now be Converted
    lead_after = client.get(f"/api/leads/{lead_id}", headers=auth_headers).json()
    assert lead_after["status"] == "Converted"

    # Second conversion attempt must fail with 400
    dup_conv = client.post(f"/api/leads/{lead_id}/convert", json={}, headers=auth_headers)
    assert dup_conv.status_code == 400


def test_audit_history_for_leads_and_deals(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """Audit logs record creation, status changes (including PATCH), and conversion."""
    c_id = client.post(
        "/api/clients",
        json={"first_name": "Marcus", "last_name": "Vance", "email": "marcus@vertex.io"},
        headers=auth_headers,
    ).json()["id"]

    lead = client.post(
        "/api/leads",
        json={"client_id": c_id, "title": "Enterprise API", "status": "New"},
        headers=auth_headers,
    ).json()
    lead_id = lead["id"]

    # Change lead status New -> Qualified
    upd_lead = client.put(
        f"/api/leads/{lead_id}",
        json={"status": "Qualified"},
        headers=auth_headers,
    )
    assert upd_lead.status_code == 200

    # Convert lead -> creates deal
    deal = client.post(
        f"/api/leads/{lead_id}/convert",
        json={"amount": 12000},
        headers=auth_headers,
    ).json()
    deal_id = deal["id"]

    # Check lead history: created, status_changed, converted
    lead_history = client.get(f"/api/lead/{lead_id}/history", headers=auth_headers)
    assert lead_history.status_code == 200
    l_actions = [item["action"] for item in lead_history.json()]
    assert "created" in l_actions
    assert "status_changed" in l_actions
    assert "converted" in l_actions

    # Move deal via PATCH (Kanban drag-and-drop): New -> In Progress -> Won
    p1 = client.patch(
        f"/api/deals/{deal_id}",
        json={"status": "In Progress"},
        headers=auth_headers,
    )
    assert p1.status_code == 200
    p2 = client.patch(
        f"/api/deals/{deal_id}",
        json={"status": "Won"},
        headers=auth_headers,
    )
    assert p2.status_code == 200

    deal_history = client.get(f"/api/deal/{deal_id}/history", headers=auth_headers)
    assert deal_history.status_code == 200
    events = deal_history.json()
    assert len(events) == 5
    actions = [e["action"] for e in events]
    assert actions.count("status_changed") == 2
    assert actions.count("automation_triggered") == 2
    assert actions.count("created") == 1
