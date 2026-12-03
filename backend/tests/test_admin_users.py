"""Admin user CRUD and password reset (Python 3.10+)."""

import sys

import pytest

pytestmark = pytest.mark.skipif(sys.version_info < (3, 10), reason="needs Python 3.10+")


def _admin_headers(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "testadmin@offmarketstream.com", "password": "Admin@123!"},
    )
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_admin_create_list_filter_delete(client):
    h = _admin_headers(client)
    create = client.post(
        "/api/admin/users",
        headers=h,
        json={
            "name": "Test Investor",
            "email": "newinv@test.com",
            "password": "Secret12!",
            "role": "investor",
            "status": "Active",
        },
    )
    assert create.status_code == 200
    uid = create.json()["id"]

    listed = client.get("/api/admin/users?q=newinv", headers=h)
    assert listed.status_code == 200
    assert any(u["id"] == uid for u in listed.json())

    dup = client.post(
        "/api/admin/users",
        headers=h,
        json={"name": "X", "email": "newinv@test.com", "password": "Secret12!", "role": "investor"},
    )
    assert dup.status_code == 400

    client.delete(f"/api/admin/users/{uid}", headers=h)


def test_password_reset_flow(client):
    h = _admin_headers(client)
    client.post(
        "/api/admin/users",
        headers=h,
        json={
            "name": "Reset Me",
            "email": "resetme@test.com",
            "password": "Oldpass12!",
            "role": "investor",
        },
    )
    req = client.post("/api/auth/password-reset/request", json={"email": "resetme@test.com"})
    assert req.status_code == 200
    path = req.json().get("resetPath")
    assert path and "token=" in path
    token = path.split("token=", 1)[1]
    conf = client.post(
        "/api/auth/password-reset/confirm",
        json={"token": token, "password": "Newpass99!"},
    )
    assert conf.status_code == 200
    login = client.post("/api/auth/login", json={"email": "resetme@test.com", "password": "Newpass99!"})
    assert login.status_code == 200