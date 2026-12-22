"""Data mining screen and the simulated TCKN lookup."""

import json

import pandas as pd
import pytest

from app.ml.model_constants import PRODUCTION_META_PATH
from app.services import mining_service


def test_endpoints_require_login(client):
    assert client.get("/api/v2/data-mining/report").status_code == 401
    assert client.get("/customer/12345678901").status_code == 401


def test_report_is_for_bank_staff(client, auth_headers):
    assert (
        client.get("/api/v2/data-mining/report", headers=auth_headers).status_code
        == 403
    )


def test_report_is_consistent(client, admin_auth_headers):
    report = client.get(
        "/api/v2/data-mining/report", headers=admin_auth_headers
    ).get_json()
    prep, cm = report["preparation"], report["evaluation"]["confusion"]
    assert (
        report["dataset"]["rows"]
        - report["dataset"]["duplicates"]
        - prep["outliers_removed"]
        == prep["rows_after_cleaning"]
    )
    assert (
        prep["train"] + prep["validation"] + prep["test"] == prep["rows_after_cleaning"]
    )
    assert sum(cm.values()) == prep["test"]
    assert sum(r["count"] for r in report["rules"]) == prep["rows_after_cleaning"]
    assert (
        sum(s["count"] for s in report["segments"]["items"])
        == prep["rows_after_cleaning"]
    )

    in_use = [c for c in report["comparison"] if c["in_use"]]
    assert len(in_use) == 1
    assert in_use[0]["accuracy"] == pytest.approx(
        (cm["tn"] + cm["tp"]) / prep["test"], abs=1e-3
    )


def test_report_belongs_to_the_model_in_use():
    """Fails when the model is replaced without running build_mining_report.py again."""
    with open(PRODUCTION_META_PATH, encoding="utf-8") as f:
        assert mining_service.load_report()["model_version"] == json.load(f)["version"]


def test_lookup_returns_a_real_dataset_record(client, auth_headers):
    first = client.get("/customer/12345678901", headers=auth_headers).get_json()
    assert first == client.get("/customer/12345678901", headers=auth_headers).get_json()
    assert first != client.get("/customer/98765432109", headers=auth_headers).get_json()

    source = pd.read_csv(
        mining_service._DATA_DIR.parent / "credit_risk_dataset.csv"
    ).loc[first["record_no"]]
    assert source["person_income"] == first["profile"]["person_income"]
    assert source["loan_intent"] == first["profile"]["loan_intent"]
    assert bool(source["loan_status"]) == first["defaulted"]


def test_looked_up_customers_can_be_evaluated(client, auth_headers):
    for number in range(10000000000, 10000000025):
        found = client.get(f"/customer/{number}", headers=auth_headers).get_json()
        result = client.post(
            "/degerlendir", headers=auth_headers, json=found["profile"]
        )
        assert result.status_code == 200, result.get_json()


@pytest.mark.parametrize("value", ["123", "abcdefghijk", "123456789012"])
def test_lookup_rejects_invalid_numbers(client, auth_headers, value):
    assert client.get(f"/customer/{value}", headers=auth_headers).status_code == 400
