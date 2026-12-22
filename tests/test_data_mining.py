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


def test_apriori_finds_the_planted_rule():
    """Everyone renting with a high loan failed to pay; nothing else matters."""
    from app.services.apriori import frequent_itemsets, rules_for

    rows = [("RENT", "HIGH", 1)] * 30 + [("RENT", "LOW", 0)] * 35
    rows += [("OWN", "HIGH", 0)] * 35 + [("OWN", "LOW", 0)] * 30
    df = pd.DataFrame(rows, columns=["home", "loan", "default"])
    items = pd.get_dummies(df[["home", "loan"]], prefix_sep="=").astype(bool)

    sets = frequent_itemsets(items, min_support=0.2, max_len=2)
    assert sets[frozenset({"home=RENT"})] == pytest.approx(0.5)
    assert frozenset({"home=RENT", "home=OWN"}) not in sets  # one value per attribute

    rules = rules_for(items, df["default"], min_support=0.1, min_confidence=0.5)
    assert [r["items"] for r in rules] == [["home=RENT", "loan=HIGH"]]
    assert rules[0]["confidence"] == 1.0
    assert rules[0]["lift"] == pytest.approx(1 / (30 / 130), abs=0.01)


def test_cross_validation_never_used_the_test_records():
    report = mining_service.load_report()
    prep, cv = report["preparation"], report["cross_validation"]
    assert cv["records"] == prep["train"] + prep["validation"]
    used = next(c for c in cv["items"] if c["in_use"])
    assert used["roc_auc_mean"] == max(c["roc_auc_mean"] for c in cv["items"])
    assert cv["baseline"]["accuracy_mean"] == pytest.approx(
        1 - report["dataset"]["default_rate"], abs=0.01
    )
    assert all(r["lift"] > 1 for r in report["associations"]["items"])
