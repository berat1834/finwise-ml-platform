"""Two-step verification and the list of open login sessions."""

import base64
import time
import uuid

import pytest

from app.services import two_factor

PASSWORD = "Ilk12345678"


@pytest.mark.parametrize(
    "seconds, code",
    [(59, "287082"), (1111111109, "081804"), (1234567890, "005924")],
)
def test_codes_match_the_rfc_6238_examples(seconds, code):
    secret = base64.b32encode(b"12345678901234567890").decode()
    assert two_factor.code_at(secret, seconds // 30) == code


def test_a_used_window_cannot_be_used_again():
    secret = two_factor.new_secret()
    now = time.time()
    code = two_factor.code_at(secret, int(now // 30))
    step = two_factor.matching_step(secret, code, now=now)
    assert step is not None
    assert two_factor.matching_step(secret, code, last_step=step, now=now) is None
    assert two_factor.matching_step(secret, "12345", now=now) is None


def make_account(client, admin_auth_headers):
    name = f"iki_{uuid.uuid4().hex[:8]}"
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


def login(client, name, password=PASSWORD, agent="Chrome/120 Windows"):
    return client.post(
        "/auth/login",
        json={"username": name, "password": password},
        headers={"User-Agent": agent},
    ).get_json()


def bearer(body):
    return {"Authorization": f"Bearer {body['access_token']}"}


def current_code(secret, offset=0):
    return two_factor.code_at(secret, int(time.time() // 30) + offset)


def test_two_step_login(client, admin_auth_headers):
    name = make_account(client, admin_auth_headers)
    headers = bearer(login(client, name))

    assert (
        client.post(
            "/auth/2fa/setup", headers=headers, json={"password": "x"}
        ).status_code
        == 400
    )
    setup = client.post(
        "/auth/2fa/setup", headers=headers, json={"password": PASSWORD}
    ).get_json()
    assert setup["uri"].startswith("otpauth://totp/FinWise")
    assert setup["qr"].startswith("data:image/svg+xml")
    secret = setup["secret"]
    assert (
        client.post(
            "/auth/2fa/enable", headers=headers, json={"code": "000000"}
        ).status_code
        == 400
    )
    enabled = client.post(
        "/auth/2fa/enable", headers=headers, json={"code": current_code(secret)}
    ).get_json()
    codes = enabled["recovery_codes"]
    assert len(codes) == 8
    me = client.get("/auth/me", headers=headers).get_json()
    assert me["two_factor_enabled"] and me["recovery_codes_left"] == 8

    # The password alone no longer opens a session
    first = login(client, name)
    assert first["two_factor_required"] and "access_token" not in first
    assert (
        client.post(
            "/auth/login/2fa", json={"challenge": first["challenge"], "code": "000000"}
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/auth/login/2fa", json={"challenge": "sahte", "code": "000000"}
        ).status_code
        == 401
    )
    # The window used to enable it is spent, so use the next one
    ok = client.post(
        "/auth/login/2fa",
        json={"challenge": first["challenge"], "code": current_code(secret, 1)},
    ).get_json()
    assert client.get("/auth/me", headers=bearer(ok)).status_code == 200

    # A recovery code works once
    second = login(client, name)
    body = {"challenge": second["challenge"], "code": codes[0]}
    assert client.post("/auth/login/2fa", json=body).status_code == 200
    third = login(client, name)
    body = {"challenge": third["challenge"], "code": codes[0]}
    assert client.post("/auth/login/2fa", json=body).status_code == 401


def test_admin_can_reset_a_lost_phone(client, admin_auth_headers):
    name = make_account(client, admin_auth_headers)
    headers = bearer(login(client, name))
    secret = client.post(
        "/auth/2fa/setup", headers=headers, json={"password": PASSWORD}
    ).get_json()["secret"]
    client.post(
        "/auth/2fa/enable", headers=headers, json={"code": current_code(secret)}
    )
    users = client.get("/auth/admin/users", headers=admin_auth_headers).get_json()[
        "users"
    ]
    uid = next(u["id"] for u in users if u["username"] == name)

    resp = client.patch(
        f"/auth/admin/users/{uid}",
        headers=admin_auth_headers,
        json={"reset_two_factor": True},
    )
    assert resp.status_code == 200
    assert client.get("/auth/me", headers=headers).status_code == 401  # sessions closed
    assert "access_token" in login(client, name)


def test_sessions_can_be_listed_and_closed(client, admin_auth_headers):
    name = make_account(client, admin_auth_headers)
    laptop = bearer(
        login(client, name, agent="Mozilla/5.0 (Windows NT 10.0) Chrome/120")
    )
    phone = bearer(login(client, name, agent="Mozilla/5.0 (iPhone) Safari/604"))

    sessions = client.get("/auth/sessions", headers=laptop).get_json()["sessions"]
    assert len(sessions) == 2
    assert sessions[0]["current"] and sessions[0]["device"] == "Chrome, Windows"
    assert sessions[1]["device"] == "Safari, iPhone"

    assert (
        client.delete(f"/auth/sessions/{sessions[1]['id']}", headers=laptop).status_code
        == 200
    )
    assert client.get("/auth/me", headers=phone).status_code == 401
    assert client.get("/auth/me", headers=laptop).status_code == 200

    other = bearer(login(client, name))
    closed = client.post(
        "/auth/sessions/close-others", headers=laptop, json={}
    ).get_json()["closed"]
    assert closed == 1
    assert client.get("/auth/me", headers=other).status_code == 401

    assert client.post("/auth/logout", headers=laptop, json={}).status_code == 200
    assert client.get("/auth/me", headers=laptop).status_code == 401


def test_password_change_closes_the_other_sessions(client, admin_auth_headers):
    name = make_account(client, admin_auth_headers)
    here = bearer(login(client, name))
    there = bearer(login(client, name))
    resp = client.post(
        "/auth/change-password",
        headers=here,
        json={"old_password": PASSWORD, "new_password": "Yeni12345678"},
    ).get_json()
    fresh = bearer(resp)
    assert client.get("/auth/me", headers=there).status_code == 401
    sessions = client.get("/auth/sessions", headers=fresh).get_json()["sessions"]
    assert [s["current"] for s in sessions] == [True]
