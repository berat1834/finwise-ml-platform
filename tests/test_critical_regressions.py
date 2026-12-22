"""Regression tests for the critical findings (K1-K10) in docs/HATA_LISTESI.md."""

import pytest

import app_v2_secure as backend
from app.services.fraud_service import FraudService


@pytest.fixture
def evaluated_id(client, auth_headers, sample_application_data):
    resp = client.post(
        "/degerlendir", headers=auth_headers, json=sample_application_data
    )
    assert resp.status_code == 200
    return resp.get_json()["application_id"]


@pytest.mark.parametrize("name", ["JWT_SECRET_KEY", "SECRET_KEY"])
@pytest.mark.parametrize(
    "value",
    [
        "",
        "short",
        "dev-jwt-secret-CHANGE-ME-IN-PROD",
        "dev-secret-key-CHANGE-ME-IN-PROD",
    ],
)
def test_insecure_secrets_are_refused(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(RuntimeError, match=name):
        backend.validate_config()


def test_clean_applicants_are_never_flagged_as_fraud(monkeypatch):
    # The old rule was disabled under pytest, which hid the bug.
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.delenv("FRAUD_DEMO_INCOME_CHECK", raising=False)
    for income in range(30_000, 130_000, 500):
        result = FraudService.evaluate(
            {
                "person_age": 32,
                "person_emp_length": 4,
                "person_income": income,
                "loan_percent_income": 0.23,
                "person_home_ownership": "RENT",
            }
        )
        assert result["is_fraud"] is False


def test_history_is_deleted_only_by_delete(client, auth_headers, evaluated_id):
    url = f"/api/v2/applications/history/{evaluated_id}"
    client.get(url, headers=auth_headers)
    assert (
        client.get(f"/explain/{evaluated_id}", headers=auth_headers).status_code == 200
    )
    assert client.delete(url, headers=auth_headers).status_code == 200
    assert (
        client.get(f"/explain/{evaluated_id}", headers=auth_headers).status_code == 404
    )


def test_simulation_matches_real_prediction(
    client, auth_headers, sample_application_data
):
    real = client.post(
        "/degerlendir", headers=auth_headers, json=sample_application_data
    ).get_json()
    resp = client.post(
        "/api/v2/simulate/approval",
        headers=auth_headers,
        json={"overrides": sample_application_data},
    )
    assert resp.status_code == 200
    assert resp.get_json()["simulated"]["onay_olasiligi"] == pytest.approx(
        real["onay_olasiligi"], abs=1e-4
    )


def test_improvement_options_accept_form_strings(
    client, auth_headers, sample_application_data
):
    form = {k: str(v) for k, v in sample_application_data.items()}
    resp = client.post(
        "/api/v2/simulate/improvement-options",
        headers=auth_headers,
        json={"overrides": form},
    )
    assert resp.status_code == 200
    assert resp.get_json()["suggestions"]


def test_explanation_method_is_reported(client, auth_headers, evaluated_id):
    data = client.get(f"/explain/{evaluated_id}", headers=auth_headers).get_json()
    methods = {f["method"] for f in data["shap_top_features"]}
    assert methods == {data["explanation_method"]}


def test_model_reload_requires_admin(client, auth_headers, admin_auth_headers):
    assert client.post("/admin/reload-model", headers=auth_headers).status_code == 403
    assert (
        client.post("/admin/reload-model", headers=admin_auth_headers).status_code
        == 200
    )


def test_probes_are_not_rate_limited(client, monkeypatch):
    monkeypatch.setattr(backend.limiter, "enabled", True)
    for path in ("/health", "/metrics"):
        assert {client.get(path).status_code for _ in range(60)} == {200}
