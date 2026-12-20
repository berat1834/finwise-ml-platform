"""Administration screen: only admins may use it, and they cannot lock themselves out."""

import uuid

import pytest

PASSWORD = "Ilk12345678"


@pytest.fixture
def member(client, admin_auth_headers):
    """A normal account created through the admin endpoint."""
    name = f"uye_{uuid.uuid4().hex[:8]}"
    resp = client.post(
        "/auth/admin/create-user",
        headers=admin_auth_headers,
        json={
            "username": name,
            "email": f"{name}@example.com",
            "password": PASSWORD,
            "role": "analyst",
        },
    )
    assert resp.status_code == 201
    users = client.get("/auth/admin/users", headers=admin_auth_headers).get_json()[
        "users"
    ]
    return next(u for u in users if u["username"] == name)


def login(client, name, password):
    resp = client.post("/auth/login", json={"username": name, "password": password})
    return resp.status_code, {
        "Authorization": f"Bearer {(resp.get_json() or {}).get('access_token')}"
    }


def patch(client, headers, user_id, **changes):
    return client.patch(f"/auth/admin/users/{user_id}", headers=headers, json=changes)


def test_normal_users_are_refused(client, auth_headers, member):
    assert client.get("/auth/admin/users", headers=auth_headers).status_code == 403
    assert client.get("/auth/admin/audit-log", headers=auth_headers).status_code == 403
    assert patch(client, auth_headers, member["id"], role="admin").status_code == 403
    assert client.get("/auth/admin/users").status_code == 401


def test_user_list_never_contains_passwords(client, admin_auth_headers, member):
    assert "password_hash" not in member
    assert member["application_count"] == 0 and member["is_active"] is True


def test_closing_an_account_ends_its_session(client, admin_auth_headers, member):
    _, session = login(client, member["username"], PASSWORD)
    assert (
        patch(client, admin_auth_headers, member["id"], is_active=False).status_code
        == 200
    )
    assert client.get("/auth/me", headers=session).status_code == 401
    assert login(client, member["username"], PASSWORD)[0] == 401
    assert (
        patch(client, admin_auth_headers, member["id"], is_active=True).status_code
        == 200
    )
    assert login(client, member["username"], PASSWORD)[0] == 200


def test_password_reset(client, admin_auth_headers, member):
    assert (
        patch(client, admin_auth_headers, member["id"], new_password="kisa").status_code
        == 400
    )
    assert (
        patch(
            client, admin_auth_headers, member["id"], new_password="Yeni1234567"
        ).status_code
        == 200
    )
    assert login(client, member["username"], PASSWORD)[0] == 401
    assert login(client, member["username"], "Yeni1234567")[0] == 200


def test_invalid_changes_are_refused(client, admin_auth_headers, member):
    for changes in ({}, {"role": "superuser"}, {"is_active": "hayir"}):
        assert (
            patch(client, admin_auth_headers, member["id"], **changes).status_code
            == 400
        )
    assert patch(client, admin_auth_headers, 10**9, role="admin").status_code == 404


def test_admin_cannot_change_own_account_here(client, admin_auth_headers):
    users = client.get("/auth/admin/users", headers=admin_auth_headers).get_json()[
        "users"
    ]
    me = next(u for u in users if u["username"] == "admin_test")
    assert (
        patch(client, admin_auth_headers, me["id"], role="analyst").status_code == 400
    )
    assert (
        patch(client, admin_auth_headers, me["id"], is_active=False).status_code == 400
    )


def test_changes_are_audited_without_the_password(client, admin_auth_headers, member):
    patch(client, admin_auth_headers, member["id"], new_password="Gizli1234567")
    resp = client.get("/auth/admin/audit-log", headers=admin_auth_headers)
    assert resp.get_json()["entries"][0]["event_type"] == "auth_admin_update_user"
    assert "Gizli1234567" not in resp.get_data(as_text=True)


def test_admin_sees_who_evaluated_and_totals_are_scoped(
    client, admin_auth_headers, member, sample_application_data
):
    _, session = login(client, member["username"], PASSWORD)
    client.post("/degerlendir", headers=session, json=sample_application_data)
    newest = client.get(
        "/api/v2/applications/history?limit=1", headers=admin_auth_headers
    ).get_json()["applications"][0]
    assert (
        newest["evaluated_by"] == member["username"]
        and newest["is_overridden"] is False
    )
    assert (
        client.get("/istatistik", headers=session).get_json()["total_applications"] == 1
    )
    assert (
        client.get("/istatistik", headers=admin_auth_headers).get_json()[
            "total_applications"
        ]
        >= 1
    )
