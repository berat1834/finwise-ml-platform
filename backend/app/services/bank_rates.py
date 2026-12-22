"""Instalments from the loan rates that banks publish on their own pages.

The rates live in data/bank_rates.json. To refresh them, open each bank's link, correct the
rate and its conditions, and set ``checked_at``. Never enter a rate the bank does not publish:
a bank with an empty ``rates`` list is shown with its link only.
"""

import json
from datetime import date
from functools import lru_cache
from pathlib import Path

_RATES_PATH = Path(__file__).resolve().parents[2] / "data" / "bank_rates.json"

TERMS = (6, 12, 18, 24, 36)
MIN_AMOUNT, MAX_AMOUNT = 1_000, 10_000_000
# KKDF 15% + BSMV 15% of the interest; reproduces the instalments published by the banks
TAX_FACTOR = 1.30
STALE_AFTER_DAYS = 30
# Legal limit for loans opened since 17 December 2026
LONG_TERM_MAX_AMOUNT = 250_000
LONG_TERM, SHORT_TERM = 36, 24


def max_term(amount: float) -> int:
    return LONG_TERM if amount <= LONG_TERM_MAX_AMOUNT else SHORT_TERM


@lru_cache(maxsize=1)
def load_rates() -> dict:
    with open(_RATES_PATH, encoding="utf-8") as f:
        return json.load(f)


def monthly_instalment(amount: float, monthly_rate: float, term: int) -> float:
    """``monthly_rate`` is the advertised percentage, before taxes."""
    rate = monthly_rate / 100 * TAX_FACTOR
    if rate == 0:
        return amount / term
    return amount * rate / (1 - (1 + rate) ** -term)


def annual_cost(net_amount: float, instalment: float, term: int) -> float:
    """Yearly compounded cost (%) of receiving ``net_amount`` and repaying the instalments."""
    low, high = 0.0, 1.0
    for _ in range(60):  # bisection on the monthly rate
        mid = (low + high) / 2
        present_value = (
            instalment * term
            if mid == 0
            else instalment * (1 - (1 + mid) ** -term) / mid
        )
        low, high = (mid, high) if present_value > net_amount else (low, mid)
    return round(((1 + low) ** 12 - 1) * 100, 2)


def _matching_rate(bank: dict, amount: float, term: int) -> dict | None:
    matches = [
        r
        for r in bank["rates"]
        if (r["max_amount"] is None or amount <= r["max_amount"])
        and (r["terms"] is None or term in r["terms"])
    ]
    return min(matches, key=lambda r: r["monthly_rate"], default=None)


# Common banking practice, not a legal limit: all monthly debt payments together should
# stay around half of the monthly income at most.
BURDEN_WATCH, BURDEN_HIGH = 0.30, 0.50


def payment_burden(amount: float, annual_income: float) -> dict | None:
    """Instalment at the lowest published rate over the longest allowed term, as a share of
    the monthly income. The model never sees interest, so this rule covers what it misses.
    """
    term = max_term(amount)
    best = None
    for bank in load_rates()["banks"]:
        rate = _matching_rate(bank, amount, term)
        if rate and (best is None or rate["monthly_rate"] < best[1]["monthly_rate"]):
            best = (bank, rate)
    if best is None or annual_income <= 0:
        return None
    bank, rate = best
    instalment = monthly_instalment(amount, rate["monthly_rate"], term)
    share = instalment / (annual_income / 12)
    return {
        "term": term,
        "bank_name": bank["name"],
        "monthly_rate": rate["monthly_rate"],
        "instalment": round(instalment, 2),
        "monthly_income": round(annual_income / 12, 2),
        "share": round(share, 4),
        "level": (
            "high" if share > BURDEN_HIGH else "watch" if share > BURDEN_WATCH else "ok"
        ),
    }


def bank_offers(amount: float, term: int, today: date | None = None) -> dict:
    data = load_rates()
    offers, links = [], []
    for bank in data["banks"]:
        rate = _matching_rate(bank, amount, term)
        if rate is None:
            links.append(
                {"bank_id": bank["id"], "bank_name": bank["name"], "url": bank["url"]}
            )
            continue
        instalment = monthly_instalment(amount, rate["monthly_rate"], term)
        fee = amount * rate["fee_rate"] / 100
        offers.append(
            {
                "bank_id": bank["id"],
                "bank_name": bank["name"],
                "url": bank["url"],
                "condition": rate["condition"],
                "monthly_interest_rate": rate["monthly_rate"],
                "monthly_installment": round(instalment, 2),
                "processing_fee": round(fee, 2),
                "total_repayment": round(instalment * term + fee, 2),
                "annual_cost_rate": annual_cost(amount - fee, instalment, term),
            }
        )
    offers.sort(key=lambda o: o["total_repayment"])
    checked_at = date.fromisoformat(data["checked_at"])
    return {
        "status": "ok",
        "loan_amount": amount,
        "term_months": term,
        "currency": "TRY",
        "checked_at": data["checked_at"],
        "stale": ((today or date.today()) - checked_at).days > STALE_AFTER_DAYS,
        "offers": offers,
        "other_banks": links,
    }
