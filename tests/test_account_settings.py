"""Settings: the e-mail needs the password, and the person sees their recent logins."""

import uuid

PASSWORD = "Ilk12345678"


def make_account(client, admin_auth_headers):
    name = f"ayar_{uuid.uuid4().hex[:8]}"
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
    return name


def login(client, name, password=PASSWORD):
    resp = client.post("/auth/login", json={"username": name, "password": password})
    token = (resp.get_json() or {}).get("access_token")
    return {"Authorization": f"Bearer {token}"} if token else None


def test_email_change_needs_the_password(client, admin_auth_headers):
    name = make_account(client, admin_auth_headers)
    headers = login(client, name)
    new = f"{name}@yeni.example.com"

    def change(password):
        return client.put(
            "/auth/update-profile",
            headers=headers,
            json={"email": new, "password": password},
        )

    assert change("YanlisSifre1").status_code == 400
    assert client.get("/auth/me", headers=headers).get_json()["email"] != new
    assert change(PASSWORD).status_code == 200
    assert client.get("/auth/me", headers=headers).get_json()["email"] == new


def test_profile_shows_previous_login_and_failed_attempts(client, admin_auth_headers):
    name = make_account(client, admin_auth_headers)
    first = login(client, name)
    me = client.get("/auth/me", headers=first).get_json()
    assert me["previous_login"] is None  # the first login has no previous one

    assert login(client, name, "YanlisSifre1") is None
    assert login(client, name, "YanlisSifre2") is None
    me = client.get("/auth/me", headers=login(client, name)).get_json()
    assert me["previous_login"] is not None
    assert me["failed_logins_since_previous"] == 2
    assert [e["success"] for e in me["recent_logins"][:4]] == [True, False, False, True]
