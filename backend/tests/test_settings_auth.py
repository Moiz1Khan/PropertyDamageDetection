"""API integration tests (require Python 3.10+)."""

import sys

import pytest

pytestmark = pytest.mark.skipif(sys.version_info < (3, 10), reason="SQLAlchemy 2 annotations need 3.10+")


def test_inactive_user_blocked(client):
    from app.auth import create_access_token
    from app.database import SessionLocal
    from app.models import User

    db = SessionLocal()
    user = db.query(User).filter(User.email == "inactive@test.com").first()
    db.close()
    token = create_access_token(user.id)
    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 403


def test_admin_settings_flow(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "testadmin@offmarketstream.com", "password": "Admin@123!"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    get_r = client.get("/api/admin/settings", headers=headers)
    assert get_r.status_code == 200
    body = get_r.json()
    assert body["values"]["mao_arv_rule_pct"] == 0.7

    bad = client.patch(
        "/api/admin/settings",
        headers=headers,
        json={"values": {"mao_arv_rule_pct": 2.0}},
    )
    assert bad.status_code == 400

    good = client.patch(
        "/api/admin/settings",
        headers=headers,
        json={"values": {"mao_arv_rule_pct": 0.65, "wholesale_fee": 12000}},
    )
    assert good.status_code == 200
    assert good.json()["values"]["mao_arv_rule_pct"] == 0.65
    assert len(good.json()["recentAudit"]) >= 1

    reset = client.post("/api/admin/settings/reset", headers=headers)
    assert reset.status_code == 200
    assert reset.json()["values"]["mao_arv_rule_pct"] == 0.7


def test_registration_closed(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "testadmin@offmarketstream.com", "password": "Admin@123!"},
    )
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    client.patch(
        "/api/admin/settings",
        headers=headers,
        json={"values": {"registration_open": False}},
    )
    reg = client.post(
        "/api/auth/register",
        json={"name": "X", "email": "newuser@test.com", "password": "password123"},
    )
    assert reg.status_code == 403
    client.patch(
        "/api/admin/settings",
        headers=headers,
        json={"values": {"registration_open": True}},
    )