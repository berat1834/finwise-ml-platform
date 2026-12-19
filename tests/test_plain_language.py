"""Explanations must be understandable and must match the stored decision."""
import re

import pytest

from app.services.plain_language import answer_question

TECHNICAL = re.compile(r"person_|loan_|cb_|SHAP|threshold|fraud|temerrüt", re.IGNORECASE)


def evaluate(client, headers, data):
    resp = client.post("/degerlendir", headers=headers, json=data)
    assert resp.status_code == 200
    return resp.get_json()


def ask(client, headers, question, application_id=None):
    resp = client.post("/api/v2/ai-risk-assistant", headers=headers,
                       json={"question": question, "application_id": application_id})
    assert resp.status_code == 200
    return resp.get_json()


def test_decision_has_jargon_free_reasons(client, auth_headers, high_risk_application_data):
    result = evaluate(client, auth_headers, high_risk_application_data)
    assert "uygun bulunmadı" in result["summary"]
    texts = [r["text"] for r in result["reasons"]]
    assert "Geçmişte ödenmemiş bir borç kaydı var." in texts
    assert not any(TECHNICAL.search(t) for t in [result["summary"], *texts])


def test_assistant_explains_the_actual_decision(client, auth_headers, sample_application_data, high_risk_application_data):
    rejected = evaluate(client, auth_headers, high_risk_application_data)["application_id"]
    approved = evaluate(client, auth_headers, sample_application_data)["application_id"]
    assert "ödenmemiş bir borç" in ask(client, auth_headers, "Neden reddedildi?", rejected)["answer"]
    assert "uygun bulundu" in ask(client, auth_headers, "NEDEN?", approved)["answer"]
    assert "daha düşük" in ask(client, auth_headers, "Onay şansımı nasıl artırırım?", rejected)["answer"].lower()
    assert ask(client, auth_headers, "neden", 10**9)["context_used"] is False


def test_assistant_does_not_invent_answers():
    decision = {"approved": True, "summary": "Özet.", "factors": []}
    assert "hazır bir yanıtım yok" in answer_question("Hava nasıl?", decision)
    assert "formunu doldurup" in answer_question("merhaba", None)


@pytest.mark.parametrize("body", [{}, {"amount": -5000}, {"amount": "abc"}, {"amount": 5000, "term_months": 15}])
def test_bank_calculator_rejects_invalid_input(client, auth_headers, body):
    assert client.post("/api/v2/bank-offers", headers=auth_headers, json=body).status_code == 400


def test_annual_cost_is_compounded_and_includes_the_fee(client, auth_headers):
    offers = client.post("/api/v2/bank-offers", headers=auth_headers,
                         json={"amount": 100_000, "term_months": 12}).get_json()["offers"]
    for offer in offers:
        monthly = offer["monthly_interest_rate"] * 1.2 / 100
        without_fee = ((1 + monthly) ** 12 - 1) * 100
        if offer["processing_fee"]:
            assert offer["annual_cost_rate"] > without_fee
        else:
            assert offer["annual_cost_rate"] == pytest.approx(without_fee, abs=0.5)


def test_dashboard_trend_counts_today(client, auth_headers, sample_application_data):
    evaluate(client, auth_headers, sample_application_data)
    trend = client.get("/api/dashboard-stats", headers=auth_headers).get_json()["chart_data"]["trend"]
    assert len(trend["labels"]) == 7 and trend["data"][-1] >= 1
