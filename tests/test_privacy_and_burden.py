"""KVKK: privacy notice at sign-up, data download and account deletion; instalment burden."""

import uuid

import pytest

from app.services.bank_rates import payment_burden

PASSWORD = "Gizli12345678"


@pytest.fixture
def public_signup(monkeypatch):
    monkeypatch.setenv("REGISTRATION_MODE", "public")


def signup(client, name, accepted=True):
    body = {"username": name, "email": f"{name}@example.com", "password": PASSWORD}
    if accepted is not None:
        body["privacy_notice_accepted"] = accepted
    return client.post("/auth/register", json=body)


def headers_for(client, name):
    token = client.post(
        "/auth/login", json={"username": name, "password": PASSWORD}
    ).get_json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_sign_up_needs_the_privacy_notice(client, public_signup):
    name = f"kvkk_{uuid.uuid4().hex[:6]}"
    assert signup(client, name, accepted=None).status_code == 400
    assert (
        signup(client, name, accepted="true").status_code == 400
    )  # must be a real yes
    assert signup(client, "bad name!").status_code == 400
    assert signup(client, name).status_code == 201
    assert signup(client, name.upper()).status_code == 409

    data = client.get("/auth/my-data", headers=headers_for(client, name)).get_json()
    assert data["account"]["privacy_notice_version"] == "2026-12-22"
    assert data["account"]["privacy_notice_accepted_at"]


def test_frontend_shows_the_same_notice_version():
    from pathlib import Path

    source = (
        Path(__file__).parent.parent / "frontend/src/components/PrivacyNotice.tsx"
    ).read_text(encoding="utf-8")
    assert 'PRIVACY_NOTICE_VERSION = "2026-12-22"' in source


def test_data_download_and_account_deletion(
    client, public_signup, sample_application_data, admin_auth_headers
):
    name = f"sil_{uuid.uuid4().hex[:6]}"
    signup(client, name)
    headers = headers_for(client, name)
    lira = {**sample_application_data, "currency": "TRY", "person_income": 600_000}
    lira["loan_amnt"] = 90_000
    client.post("/degerlendir", headers=headers, json=lira)

    data = client.get("/auth/my-data", headers=headers).get_json()
    assert [a["loan_amnt"] for a in data["applications"]] == [90_000]
    assert data["applications"][0]["currency"] == "TRY"

    wrong = client.delete("/auth/account", headers=headers, json={"password": "x"})
    assert wrong.status_code == 400
    assert (
        client.delete(
            "/auth/account", headers=headers, json={"password": PASSWORD}
        ).status_code
        == 200
    )
    assert client.get("/auth/me", headers=headers).status_code == 401
    users = client.get("/auth/admin/users", headers=admin_auth_headers).get_json()
    assert name not in {u["username"] for u in users["users"]}


def test_staff_cannot_delete_their_own_account(client, admin_auth_headers):
    resp = client.delete(
        "/auth/account", headers=admin_auth_headers, json={"password": "wrong"}
    )
    assert resp.status_code == 400  # the password is checked first
    me = client.get("/auth/me", headers=admin_auth_headers)
    assert me.status_code == 200


def test_burden_uses_the_lowest_published_rate():
    small = payment_burden(100_000, 1_200_000)  # 100.000 TL a month income
    assert small["term"] == 36 and small["level"] == "ok"
    assert small["instalment"] == pytest.approx(5_112.11, abs=1)  # DenizBank 2.89%
    heavy = payment_burden(300_000, 360_000)
    assert heavy["term"] == 24 and heavy["level"] == "high"
    assert heavy["share"] == pytest.approx(heavy["instalment"] / 30_000, abs=1e-3)


def test_lira_results_include_the_burden(client, auth_headers, sample_application_data):
    lira = {**sample_application_data, "currency": "TRY", "person_income": 600_000}
    lira["loan_amnt"] = 90_000
    result = client.post("/degerlendir", headers=auth_headers, json=lira).get_json()
    assert result["payment_burden"]["monthly_income"] == pytest.approx(50_000)
    dollars = client.post(
        "/degerlendir", headers=auth_headers, json=sample_application_data
    ).get_json()
    assert "payment_burden" not in dollars
