"""Finds the smallest changes with which the model would approve a refused application."""

import math

from app.ml.inference import predict_rejection_proba
from app.services.currency import Currency
from app.utils.data_utils import engineer_features, remove_leakage_columns
import pandas as pd

STEPS = [i / 40 for i in range(1, 41)]  # changes of 2.5% up to 100%
MAX_CUT = 0.9
_ROUND_TO = {"TRY": 1000, "USD": 100}


def _round(value: float, currency: Currency, direction) -> int:
    unit = _ROUND_TO[currency.code]
    return int(direction(value / unit) * unit)


def find_approval_paths(
    base: dict, apply, model, threshold: float, currency: Currency
) -> list[dict]:
    """``apply(base, changes)`` returns the application with changed model-dollar values."""
    loan = base["loan_amnt"] * currency.rate
    income = base["person_income"] * currency.rate

    def less_loan(step):
        return _round(loan * (1 - step), currency, math.floor)

    def more_income(step):
        return _round(income * (1 + step), currency, math.ceil)

    families = {
        "lower_loan": [{"loan_amnt": less_loan(s)} for s in STEPS if s <= MAX_CUT],
        "higher_income": [{"person_income": more_income(s)} for s in STEPS],
        "both": [
            {"loan_amnt": less_loan(s), "person_income": more_income(s)}
            for s in STEPS
            if s <= MAX_CUT
        ],
    }
    if base["cb_person_default_on_file"] == "Y":
        families["clean_record"] = [{"cb_person_default_on_file": "N"}]

    paths = []
    for code, changes in families.items():
        # Only amounts that the application form would accept
        changes = [
            c
            for c in changes
            if c.get("loan_amnt", currency.max_loan) >= currency.min_loan
            and c.get("person_income", 0) <= currency.max_income
        ]
        if not changes:
            continue
        rows = [
            apply(
                base,
                {
                    k: currency.to_model(v) if isinstance(v, int) else v
                    for k, v in change.items()
                },
            )
            for change in changes
        ]
        table = remove_leakage_columns(engineer_features(pd.DataFrame(rows)))
        risks = predict_rejection_proba(model, table)
        for i, change in enumerate(changes):
            # The risk does not fall evenly, so the next two steps must be approved as well
            if (risks[i : i + 3] < threshold).all():
                paths.append(
                    {"code": code, **change, "risk": round(float(risks[i]), 4)}
                )
                break
    return paths
