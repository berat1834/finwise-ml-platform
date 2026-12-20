"""Lira and dollar amounts, published bank rates and the cleaned dataset."""

import re
from datetime import date
from pathlib import Path

import pytest

from app.services import bank_rates
from app.services.currency import TL_PER_MODEL_DOLLAR, format_totals
from app.utils.data_utils import clean_records, load_credit_data
from models import Application

ROOT = Path(__file__).parent.parent


def evaluate(client, headers, data):
    return client.post("/degerlendir", headers=headers, json=data)


def in_lira(data):
    return {
        **data,
        "currency": "TRY",
        "person_income": data["person_income"] * TL_PER_MODEL_DOLLAR,
        "loan_amnt": data["loan_amnt"] * TL_PER_MODEL_DOLLAR,
    }


def test_frontend_uses_the_same_conversion():
    source = (ROOT / "frontend/src/lib/currency.ts").read_text(encoding="utf-8")
    assert (
        float(re.search(r"TL_PER_MODEL_DOLLAR = ([\d.]+)", source).group(1))
        == TL_PER_MODEL_DOLLAR
    )


def test_equal_purchasing_power_gives_equal_risk(
    client, auth_headers, sample_application_data
):
    dollars = evaluate(client, auth_headers, sample_application_data).get_json()
    lira = evaluate(client, auth_headers, in_lira(sample_application_data)).get_json()
    assert lira["red_olasiligi"] == pytest.approx(dollars["red_olasiligi"], abs=1e-4)


def test_amounts_come_back_as_typed(app, client, auth_headers, sample_application_data):
    data = {
        **sample_application_data,
        "currency": "TRY",
        "person_income": 640_000,
        "loan_amnt": 100_000,
    }
    application_id = evaluate(client, auth_headers, data).get_json()["application_id"]
    with app.app_context():
        assert Application.query.filter_by(
            id=application_id
        ).one().person_income == pytest.approx(640_000 / TL_PER_MODEL_DOLLAR)
    row = client.get(
        "/api/v2/applications/history?limit=1", headers=auth_headers
    ).get_json()["applications"][0]
    assert (
        row["id"],
        row["currency"],
        row["loan_amnt"],
        row["form_data"]["person_income"],
    ) == (application_id, "TRY", 100_000, 640_000)
    assert (
        client.get(
            f"/api/v2/applications/{application_id}/report/pdf", headers=auth_headers
        ).status_code
        == 200
    )


def test_limits_and_messages_follow_the_currency(
    client, auth_headers, sample_application_data
):
    response = evaluate(
        client,
        auth_headers,
        {**sample_application_data, "currency": "TRY", "loan_amnt": 9_000},
    )
    assert response.status_code == 400 and "10.000 TL" in response.get_json()["error"]
    assert (
        evaluate(
            client, auth_headers, {**sample_application_data, "currency": "EUR"}
        ).status_code
        == 400
    )


def test_scenarios_use_the_chosen_currency(
    client, auth_headers, sample_application_data
):
    results = [
        client.post(
            "/api/v2/simulate/improvement-options",
            headers=auth_headers,
            json={"overrides": data},
        ).get_json()["original"]
        for data in (sample_application_data, in_lira(sample_application_data))
    ]
    assert results[0]["red_olasiligi"] == pytest.approx(
        results[1]["red_olasiligi"], abs=1e-4
    )


def test_totals_are_not_mixed_between_currencies():
    assert (
        format_totals([("TRY", 1000, 17.74), (None, 500, None), ("USD", 200, 1.0)])
        == "17.740 TL + 700 $"
    )
    assert format_totals([]) == "0"


@pytest.mark.parametrize(
    "amount, rate, term, published",
    [
        (100_000, 2.69, 12, 10_346.57),  # QNB
        (250_000, 2.99, 24, 16_207.56),  # QNB
        (100_000, 2.89, 36, 5_112.11),  # DenizBank
        (100_000, 3.89, 36, 6_087.76),  # Garanti BBVA
    ],
)
def test_instalments_match_the_banks_own_tables(amount, rate, term, published):
    assert bank_rates.monthly_instalment(amount, rate, term) == pytest.approx(
        published, abs=0.02
    )


def test_offers_only_contain_rates_that_apply(client, auth_headers):
    def offers(amount, term):
        return client.post(
            "/api/v2/bank-offers",
            headers=auth_headers,
            json={"amount": amount, "term_months": term},
        )

    small = offers(100_000, 12).get_json()
    assert small["offers"][0]["bank_id"] == "qnb"
    assert "qnb" not in {o["bank_id"] for o in offers(300_000, 12).get_json()["offers"]}
    assert "akbank" in {b["bank_id"] for b in small["other_banks"]}
    assert all(
        o["annual_cost_rate"] > o["monthly_interest_rate"] * 12 for o in small["offers"]
    )
    assert offers(250_000, 36).status_code == 200
    assert offers(250_001, 36).status_code == 400  # legal limit: 24 months


def test_old_rates_are_marked():
    checked = date.fromisoformat(bank_rates.load_rates()["checked_at"])
    assert bank_rates.bank_offers(100_000, 12, today=checked)["stale"] is False
    assert (
        bank_rates.bank_offers(
            100_000, 12, today=date.fromordinal(checked.toordinal() + 31)
        )["stale"]
        is True
    )


def test_duplicates_and_impossible_records_are_removed():
    raw = load_credit_data(str(ROOT / "backend/credit_risk_dataset.csv"))
    cleaned = clean_records(raw)
    assert raw.duplicated().sum() == 165
    assert not cleaned.duplicated().any()
    assert (
        cleaned["person_age"].max() <= 100 and cleaned["person_emp_length"].max() <= 60
    )
