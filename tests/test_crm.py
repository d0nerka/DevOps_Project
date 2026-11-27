from fastapi.testclient import TestClient


def test_client_crud_and_search(client: TestClient, auth_headers: dict[str, str]) -> None:
    create_res = client.post(
        "/api/clients",
        json={
            "first_name": "John",
            "last_name": "Doe",
            "email": "john@acme.com",
            "phone": "+123456789",
            "company": "Acme Corp",
        },
        headers=auth_headers,
    )
    assert create_res.status_code == 201
    client_id = create_res.json()["id"]

    list_res = client.get("/api/clients?search=Acme", headers=auth_headers)
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1

    update_res = client.put(
        f"/api/clients/{client_id}",
        json={"company": "Acme Global"},
        headers=auth_headers,
    )
    assert update_res.status_code == 200
    assert update_res.json()["company"] == "Acme Global"

    del_res = client.delete(f"/api/clients/{client_id}", headers=auth_headers)
    assert del_res.status_code == 204
    assert client.get(f"/api/clients/{client_id}", headers=auth_headers).status_code == 404


def test_lead_and_deal_workflow_and_dashboard(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    c_res = client.post(
        "/api/clients",
        json={
            "first_name": "Sarah",
            "last_name": "Connor",
            "email": "sarah@skynet.io",
            "company": "Cyberdyne",
        },
        headers=auth_headers,
    )
    client_id = c_res.json()["id"]

    l_res = client.post(
        "/api/leads",
        json={
            "client_id": client_id,
            "title": "Enterprise AI License",
            "status": "Qualified",
            "source": "Website",
        },
        headers=auth_headers,
    )
    assert l_res.status_code == 201
    lead_id = l_res.json()["id"]

    d_res = client.post(
        "/api/deals",
        json={
            "client_id": client_id,
            "lead_id": lead_id,
            "title": "Annual Contract",
            "amount": 15000.00,
            "status": "Won",
        },
        headers=auth_headers,
    )
    assert d_res.status_code == 201

    stats_res = client.get("/api/dashboard/stats", headers=auth_headers)
    assert stats_res.status_code == 200
    stats = stats_res.json()
    assert stats["total_clients"] == 1
    assert stats["total_leads"] == 1
    assert stats["won_deals"] == 1
    assert float(stats["total_revenue"]) == 15000.0


def test_validation_errors(client: TestClient, auth_headers: dict[str, str]) -> None:
    bad_client = client.post(
        "/api/clients",
        json={"first_name": "", "last_name": "Doe", "email": "not-an-email"},
        headers=auth_headers,
    )
    assert bad_client.status_code == 422

    bad_deal = client.post(
        "/api/deals",
        json={"client_id": 1, "title": "Negative", "amount": -100},
        headers=auth_headers,
    )
    assert bad_deal.status_code == 422
