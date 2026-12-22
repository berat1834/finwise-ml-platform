"""Regression tests for the high-priority findings (Y1-Y20) in docs/HATA_LISTESI.md."""

import numpy as np
import pytest
from werkzeug.security import generate_password_hash

import app_v2_secure as backend
from app.ml.inference import predict_rejection_proba
from app.services.drift_service import DriftService
from app.services.fairness_service import FairnessService
from models import Application, User

PASSWORD = "OtherPass123"


@pytest.fixture
def make_user(app, client):
    """Create a user and return (user id, auth headers)."""
    created = []

    def _make(username, role="analyst"):
        with app.app_context():
            user = User(
                username=username,
                email=f"{username}@example.com",
                role=role,
                password_hash=generate_password_hash(PASSWORD),
            )
            backend.db.session.add(user)
            backend.db.session.commit()
            created.append(user.id)
            uid = user.id
        token = client.post(
            "/auth/login", json={"username": username, "password": PASSWORD}
        ).get_json()["access_token"]
        return uid, {"Authorization": f"Bearer {token}"}

    yield _make
    with app.app_context():
        for uid in created:
            for row in Application.query.filter_by(analyst_id=uid):
                backend.db.session.delete(row)
            backend.AuditLog.query.filter_by(user_id=uid).update({"user_id": None})
            backend.db.session.delete(backend.db.session.get(User, uid))
        backend.db.session.commit()


def evaluate(client, headers, data, **overrides):
    return client.post("/degerlendir", headers=headers, json={**data, **overrides})


def add_application(analyst_id, income, decision="ONAYLANDI"):
    backend.db.session.add(
        Application(
            person_age=30,
            person_income=income,
            person_emp_length=5,
            person_home_ownership="RENT",
            cb_person_cred_hist_length=5,
            cb_person_default_on_file="N",
            loan_amnt=5000,
            loan_intent="PERSONAL",
            loan_grade="B",
            loan_int_rate=10,
            loan_percent_income=0.1,
            decision=decision,
            approval_probability=0.9,
            rejection_probability=0.1,
            threshold_used=0.5,
            analyst_id=analyst_id,
        )
    )


def test_other_analysts_cannot_read_an_application(
    client, make_user, sample_application_data
):
    _, owner = make_user("y1_owner")
    _, other = make_user("y1_other")
    _, manager = make_user("y1_manager", "manager")
    app_id = evaluate(client, owner, sample_application_data).get_json()[
        "application_id"
    ]

    assert client.get(f"/explain/{app_id}", headers=owner).status_code == 200
    assert client.get(f"/explain/{app_id}", headers=other).status_code == 404
    assert client.get(f"/explain/{app_id}", headers=manager).status_code == 200
    sim = client.post(
        "/api/v2/simulate/approval",
        headers=other,
        json={"base_application_id": app_id, "overrides": {"person_age": 30}},
    ).get_json()
    assert sim["original"] is None


def test_dashboard_is_scoped_and_hides_ip(client, make_user, sample_application_data):
    _, owner = make_user("y2_owner")
    _, other = make_user("y2_other")
    evaluate(client, owner, sample_application_data)
    mine = client.get("/api/dashboard-stats", headers=owner).get_json()
    assert mine["total_applications"] == 1
    assert "ip_address" not in mine["recent_logs"][0]
    assert (
        client.get("/api/dashboard-stats", headers=other).get_json()[
            "total_applications"
        ]
        == 0
    )


def test_repeated_override_volume_and_delete(
    client, make_user, sample_application_data
):
    _, owner = make_user("y3_owner")
    _, manager = make_user("y3_manager", "manager")
    ids = [
        evaluate(client, owner, sample_application_data).get_json()["application_id"]
        for _ in range(3)
    ]
    for decision in ("REDDEDİLDİ", "ONAYLANDI"):
        resp = client.post(
            "/override",
            headers=manager,
            json={"application_id": ids[0], "new_decision": decision},
        )
        assert resp.status_code == 200
    # One overridden and two untouched approvals all count towards the volume.
    assert (
        client.get("/api/dashboard-stats", headers=owner).get_json()["total_volume"]
        == "30.000 $"
    )

    assert (
        client.delete(
            f"/api/v2/applications/history/{ids[0]}", headers=owner
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v2/applications/history/clear", headers=owner, json={}
        ).get_json()["deleted_count"]
        == 2
    )


def test_ratio_is_computed_by_the_server(client, auth_headers, sample_application_data):
    data = {
        k: v for k, v in sample_application_data.items() if k != "loan_percent_income"
    }
    honest = evaluate(client, auth_headers, data).get_json()
    forged = evaluate(client, auth_headers, data, loan_percent_income=0.01).get_json()
    assert honest["red_olasiligi"] == forged["red_olasiligi"]
    assert evaluate(client, auth_headers, data, loan_amnt=60_000).status_code == 400


@pytest.mark.parametrize(
    "field,value",
    [
        ("person_emp_length", -1),
        ("cb_person_cred_hist_length", -1),
        ("person_age", float("inf")),
        ("person_income", float("nan")),
    ],
)
def test_out_of_range_numbers_are_rejected(
    client, auth_headers, sample_application_data, field, value
):
    assert (
        evaluate(
            client, auth_headers, sample_application_data, **{field: value}
        ).status_code
        == 400
    )


def test_fraud_rejection_is_stored_and_downloadable(
    client, make_user, sample_application_data
):
    _, headers = make_user("y8_user")
    result = evaluate(
        client, headers, sample_application_data, person_age=20, person_emp_length=10
    ).get_json()
    assert result["fraud_analysis"]["is_fraud"] is True
    history = client.get("/api/v2/applications/history", headers=headers).get_json()
    assert [a["decision"] for a in history["applications"]] == ["Rejected"]
    explanation = client.get(
        f"/explain/{result['application_id']}", headers=headers
    ).get_json()
    assert (
        explanation["adverse_action_reasons"] and "shap_top_features" not in explanation
    )
    pdf = client.get(
        f"/api/v2/applications/{result['application_id']}/report/pdf", headers=headers
    )
    assert pdf.status_code == 200 and b"DejaVuSans" in pdf.data


def test_http_errors_keep_their_status_and_hide_internals(
    client, auth_headers, monkeypatch
):
    assert client.get("/auth/login").status_code == 405
    monkeypatch.setattr(backend, "_visible_applications", lambda user: 1 / 0)
    resp = client.get("/explain/1", headers=auth_headers)
    assert resp.status_code == 500 and "division" not in resp.get_data(as_text=True)


def test_tokens_end_with_deactivation_and_password_change(app, client, make_user):
    uid, old = make_user("y10_user")
    resp = client.post(
        "/auth/change-password",
        headers=old,
        json={"old_password": PASSWORD, "new_password": "BrandNew456"},
    )
    new = {"Authorization": f"Bearer {resp.get_json()['access_token']}"}
    assert client.get("/auth/me", headers=old).status_code == 401
    assert client.get("/auth/me", headers=new).status_code == 200
    with app.app_context():
        User.query.filter_by(id=uid).update({"is_active": False})
        backend.db.session.commit()
    assert client.get("/auth/me", headers=new).status_code == 401


def test_large_requests_are_refused(client):
    assert (
        client.post(
            "/auth/login", json={"username": "x" * 2_000_000, "password": "x"}
        ).status_code
        == 413
    )


def test_formerly_open_endpoints_require_login(client, auth_headers):
    assert client.post("/api/v2/bank-offers", json={}).status_code == 401
    assert client.get("/health/startup").status_code == 401
    assert client.get("/health/startup", headers=auth_headers).status_code == 403


def test_expected_ratio_vote_is_deterministic():
    class Vote:
        def __init__(self, value):
            self.value = value

        def predict(self, X):
            return np.full(len(X), self.value)

    class Mitigator:
        predictors_ = [Vote(1), Vote(0)]
        weights_ = [0.3, 0.7]

    assert predict_rejection_proba(Mitigator(), np.zeros((4, 1))) == pytest.approx(
        [0.3] * 4
    )


def test_fairness_and_drift_need_and_use_live_data(app, client, make_user, monkeypatch):
    uid, headers = make_user("y17_user", role="manager")
    monkeypatch.setattr(FairnessService, "MIN_SAMPLE_SIZE", 10_000)
    monkeypatch.setattr(DriftService, "MIN_LIVE_SAMPLES", 10_000)
    report = client.get("/fairness/daily", headers=headers).get_json()
    assert (
        report["status"] == "insufficient_data"
        and report["disparate_impact_ratio"] is None
    )
    assert (
        client.get("/api/dashboard-stats", headers=headers).get_json()["di_score"]
        is None
    )
    assert (
        client.get("/api/v2/monitoring/drift", headers=headers).get_json()[
            "overall_status"
        ]
        == "INSUFFICIENT_DATA"
    )
    monkeypatch.undo()

    with app.app_context():
        # The newest 1000 rows are ours: the poorest fifth is approved half as often.
        for i in range(1000):
            add_application(uid, 20_000 + i, "REDDEDİLDİ" if i < 100 else "ONAYLANDI")
        backend.db.session.commit()
    report = client.get("/fairness/daily", headers=headers).get_json()
    assert report["disparate_impact_ratio"] == pytest.approx(0.5)
    assert report["passes_80_rule"] is False
    drift = client.get("/api/v2/monitoring/drift", headers=headers).get_json()
    assert (
        drift["overall_status"] == "CRITICAL_DRIFT"
        and drift["evaluation_window_size"] == 500
    )
