from fastapi.testclient import TestClient


def test_health_check(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_register_and_login(client: TestClient) -> None:
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "alice@example.com",
            "full_name": "Alice Smith",
            "password": "password123",
        },
    )
    assert reg.status_code == 201
    assert reg.json()["email"] == "alice@example.com"
    assert "hashed_password" not in reg.json()

    # Duplicate email should fail
    dup = client.post(
        "/api/auth/register",
        json={
            "email": "alice@example.com",
            "full_name": "Alice Smith",
            "password": "password123",
        },
    )
    assert dup.status_code == 400

    login = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "password123"},
    )
    assert login.status_code == 200
    data = login.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"


def test_login_invalid_credentials(client: TestClient) -> None:
    res = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "wrong"},
    )
    assert res.status_code == 401


def test_unauthorized_requests(client: TestClient) -> None:
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/clients").status_code == 401
    assert client.get("/api/leads").status_code == 401
    assert client.get("/api/deals").status_code == 401
    assert client.get("/api/dashboard/stats").status_code == 401
