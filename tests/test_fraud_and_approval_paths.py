"""Fraud statistics for admins, and what would turn a refusal into an approval."""

import pytest

PATHS = "/api/v2/simulate/improvement-options"
STATS = "/api/v2/offers/fraud-stats"

REFUSED = {
    "currency": "TRY",
    "person_age": 28,
    "person_income": 540_000,
    "person_emp_length": 3,
    "person_home_ownership": "RENT",
    "loan_amnt": 250_000,
    "loan_int_rate": 12,
    "loan_intent": "PERSONAL",
    "loan_grade": "C",
    "cb_person_cred_hist_length": 4,
    "cb_person_default_on_file": "N",
}


def evaluate(client, headers, data):
    return client.post("/degerlendir", headers=headers, json=data).get_json()


@pytest.mark.parametrize("currency", ["TRY", "USD"])
def test_following_a_path_really_gives_approval(client, auth_headers, currency):
    data = dict(REFUSED)
    if currency == "USD":
        data.update(currency="USD", person_income=30_000, loan_amnt=14_000)
    assert evaluate(client, auth_headers, data)["decision"] == "Rejected"

    paths = client.post(
        PATHS, headers=auth_headers, json={"overrides": data}
    ).get_json()["approval_paths"]
    assert "lower_loan" in {p["code"] for p in paths}
    for path in paths:
        changes = {k: v for k, v in path.items() if k not in ("code", "risk")}
        result = evaluate(client, auth_headers, {**data, **changes})
        assert result["decision"] == "Approved", path
        assert result["red_olasiligi"] == pytest.approx(path["risk"], abs=1e-3)


def test_approved_applications_need_no_path(client, auth_headers):
    data = {**REFUSED, "person_income": 1_500_000, "loan_amnt": 50_000}
    data["person_home_ownership"] = "OWN"
    body = client.post(PATHS, headers=auth_headers, json={"overrides": data}).get_json()
    assert body["original"]["tahmin"] == "ONAYLANDI"
    assert body["approval_paths"] == []


def test_fraud_statistics_count_blocked_applications(
    client, auth_headers, admin_auth_headers
):
    assert client.get(STATS, headers=auth_headers).status_code == 403
    before = client.get(STATS, headers=admin_auth_headers).get_json()
    blocked = evaluate(
        client, auth_headers, {**REFUSED, "person_age": 25, "person_emp_length": 20}
    )
    assert blocked["fraud_analysis"]["is_fraud"]
    evaluate(client, auth_headers, REFUSED)  # refused by the model, not by a rule

    after = client.get(STATS, headers=admin_auth_headers).get_json()
    assert after["total_applications"] == before["total_applications"] + 2
    assert after["blocked"] == before["blocked"] + 1
    count = {r["code"]: r["count"] for r in after["rules"]}
    count_before = {r["code"]: r["count"] for r in before["rules"]}
    assert count["work_years"] == count_before["work_years"] + 1
    assert count["loan_too_high"] == count_before["loan_too_high"]
    assert after["recent"][0]["application_id"] == blocked["application_id"]
    assert after["recent"][0]["reasons"]
