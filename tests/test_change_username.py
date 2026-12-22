"""Renaming an account keeps the session, the applications and the audit trail."""

import uuid

PASSWORD = "Ilk12345678"
URL = "/auth/change-username"


def make_account(client, admin_auth_headers):
    name = f"ad_{uuid.uuid4().hex[:8]}"
    client.post(
        "/auth/admin/create-user",
        headers=admin_auth_headers,
        json={
            "username": name,
            "email": f"{name}@example.com",
            "password": PASSWORD,
            "role": "analyst",
        },
    )
    token = client.post(
        "/auth/login", json={"username": name, "password": PASSWORD}
    ).get_json()["access_token"]
    return name, {"Authorization": f"Bearer {token}"}


def test_rename_keeps_everything(client, admin_auth_headers, sample_application_data):
    old, headers = make_account(client, admin_auth_headers)
    assert (
        client.post("/degerlendir", headers=headers, json=sample_application_data)
        .get_json()
        .get("application_id")
    )
    new = f"yeni_{uuid.uuid4().hex[:6]}"
    resp = client.post(
        URL, headers=headers, json={"new_username": new, "password": PASSWORD}
    )
    assert resp.status_code == 200
    fresh = {"Authorization": f"Bearer {resp.get_json()['access_token']}"}

    # The old token named the old user; the new one works and sees the old application
    assert client.get("/auth/me", headers=headers).status_code == 401
    assert client.get("/auth/me", headers=fresh).get_json()["username"] == new
    history = client.get("/api/v2/applications/history", headers=fresh).get_json()
    assert len(history["applications"]) == 1

    login = lambda name: client.post(  # noqa: E731
        "/auth/login", json={"username": name, "password": PASSWORD}
    ).status_code
    assert (login(old), login(new)) == (401, 200)


def test_rename_is_checked(client, admin_auth_headers):
    first, _ = make_account(client, admin_auth_headers)
    _, headers = make_account(client, admin_auth_headers)

    def rename(name, password=PASSWORD):
        return client.post(
            URL, headers=headers, json={"new_username": name, "password": password}
        ).status_code

    assert rename("gecerli_ad", "YanlisSifre1") == 400
    assert rename("ab") == 400
    assert rename("boşluk var") == 400
    assert rename(first.upper()) == 409  # names differ only in letter case
