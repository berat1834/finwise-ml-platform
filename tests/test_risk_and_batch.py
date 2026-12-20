"""The shown risk must be a real percentage; close calls and batches build on it."""

import pytest

from app.services import mining_service
from app.services.plain_language import (
    decision_summary,
    describe_factors,
    is_borderline,
    source_field,
)

CSV_HEADER = "person_age,person_income,person_emp_length,person_home_ownership,loan_amnt,loan_intent,cb_person_default_on_file,cb_person_cred_hist_length"
GOOD, BAD = "45,120000,15,OWN,10000,PERSONAL,N,12", "24,35000,1,RENT,20000,MEDICAL,Y,2"


def batch(client, headers, body):
    resp = client.post("/api/v2/batch-evaluate", headers=headers, json=body)
    return resp.status_code, resp.get_json()


def test_predicted_risk_matches_what_really_happened():
    bands = mining_service.load_report()["evaluation"]["calibration"]
    total = sum(b["count"] for b in bands)
    assert total == mining_service.load_report()["preparation"]["test"]
    assert (
        sum(abs(b["predicted"] - b["actual"]) * b["count"] for b in bands) / total
        < 0.03
    )


def test_explanations_are_computed_from_the_model(
    client, auth_headers, high_risk_application_data
):
    result = client.post(
        "/degerlendir", headers=auth_headers, json=high_risk_application_data
    ).get_json()
    assert result["explanation_method"] == "shap"
    names = [f["feature"] for f in result["shap_top_features"]]
    assert len(set(names)) == len(names) and not any("__" in n for n in names)


def test_model_columns_are_traced_to_form_fields():
    assert source_field("num__income_to_loan_ratio") == "loan_percent_income"
    assert (
        source_field("cat__cb_person_default_on_file_Y") == "cb_person_default_on_file"
    )
    assert source_field("cat__age_group_young_adult") == "person_age"


def test_contradicting_factor_is_not_shown():
    row = {"cb_person_default_on_file": "N"}
    assert (
        describe_factors(
            row, [{"feature": "cb_person_default_on_file", "contribution": 0.2}]
        )
        == []
    )


def test_close_results_are_marked():
    assert (
        is_borderline(0.27, 0.30)
        and is_borderline(0.34, 0.30)
        and not is_borderline(0.4, 0.30)
    )
    assert "çok yakın" in decision_summary(True, 0.27, 0.30)


@pytest.fixture
def close_application(client, admin_auth_headers, sample_application_data):
    """A stored application moved next to the limit."""
    from app.models.models import Application, db

    app_id = client.post(
        "/degerlendir", headers=admin_auth_headers, json=sample_application_data
    ).get_json()["application_id"]
    with client.application.app_context():
        record = db.session.get(Application, app_id)
        record.rejection_probability, record.decision = (
            record.threshold_used - 0.02,
            "ONAYLANDI",
        )
        db.session.commit()
    return app_id


def waiting(client, headers):
    rows = client.get(
        "/api/v2/applications/history?needs_review=1&limit=100", headers=headers
    ).get_json()["applications"]
    assert all(r["needs_review"] for r in rows)
    return [r["id"] for r in rows]


def test_confirming_a_close_result_removes_it_from_the_queue(
    client, admin_auth_headers, close_application
):
    assert close_application in waiting(client, admin_auth_headers)
    client.post(
        "/override",
        headers=admin_auth_headers,
        json={
            "application_id": close_application,
            "new_decision": "ONAYLANDI",
            "reason": "Belgeler uygun",
        },
    )
    assert close_application not in waiting(client, admin_auth_headers)
    rows = client.get(
        "/api/v2/applications/history?limit=100", headers=admin_auth_headers
    ).get_json()["applications"]
    assert (
        next(r for r in rows if r["id"] == close_application)["is_overridden"] is False
    )


def test_batch_is_for_authorised_staff(client, auth_headers):
    assert batch(client, auth_headers, {"sample": True})[0] == 403
    assert (
        client.post("/api/v2/batch-evaluate", json={"sample": True}).status_code == 401
    )


def test_batch_sorts_by_risk_and_reports_bad_rows(client, admin_auth_headers):
    status, result = batch(
        client,
        admin_auth_headers,
        {"csv": "\n".join([CSV_HEADER, GOOD, "abc,1,1,OWN,1,PERSONAL,N,1", BAD])},
    )
    assert status == 200
    assert (result["evaluated"], result["skipped"], result["errors"][0]["line"]) == (
        2,
        1,
        3,
    )
    assert [i["line"] for i in result["items"]] == [4, 2]
    assert result["accuracy"] is None


def test_batch_matches_a_single_evaluation(
    client, admin_auth_headers, sample_application_data
):
    single = client.post(
        "/degerlendir", headers=admin_auth_headers, json=sample_application_data
    ).get_json()
    names = CSV_HEADER.split(",")
    text = (
        ";".join(names)
        + "\n"
        + ";".join(str(sample_application_data[n]) for n in names)
    )
    assert batch(client, admin_auth_headers, {"csv": text})[1]["items"][0][
        "risk"
    ] == pytest.approx(single["red_olasiligi"], abs=1e-4)


def test_batch_sample_compares_with_known_outcomes(client, admin_auth_headers):
    status, result = batch(client, admin_auth_headers, {"sample": True})
    assert status == 200 and result["evaluated"] == 500 and result["accuracy"] > 0.8
    assert sum(b["count"] for b in result["bands"]) == 500


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"csv": ""},
        {"csv": 5},
        {"csv": "a,b\n1,2"},
        {"csv": CSV_HEADER},
        {"csv": "\n".join([CSV_HEADER, *[GOOD] * 2001])},
    ],
)
def test_batch_refuses_unusable_files(client, admin_auth_headers, body):
    status, result = batch(client, admin_auth_headers, body)
    assert status == 400 and result["error"]
