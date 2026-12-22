"""Read access to the artifacts produced by build_mining_report.py."""

import hashlib
import json
from functools import lru_cache
from pathlib import Path

import pandas as pd

_DATA_DIR = Path(__file__).resolve().parents[2] / "data"

PROFILE_FIELDS = (
    "person_age",
    "person_income",
    "person_emp_length",
    "person_home_ownership",
    "loan_amnt",
    "loan_intent",
    "loan_grade",
    "loan_int_rate",
    "loan_percent_income",
    "cb_person_default_on_file",
    "cb_person_cred_hist_length",
)


@lru_cache(maxsize=1)
def load_report() -> dict:
    with open(_DATA_DIR / "mining_report.json", encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def _demo_customers() -> pd.DataFrame:
    return pd.read_csv(_DATA_DIR / "demo_customers.csv")


def find_demo_customer(tckn: str) -> dict:
    """Map a number to one held-out dataset record; the same number always gives the same record.

    The dataset has no identity numbers, so the link between number and person is simulated.
    """
    customers = _demo_customers()
    index = int(hashlib.sha256(tckn.encode()).hexdigest(), 16) % len(customers)
    row = customers.iloc[index]
    # item() turns numpy values into plain JSON types
    profile = {
        name: getattr(row[name], "item", lambda value=row[name]: value)()
        for name in PROFILE_FIELDS
    }
    profile["person_emp_length"] = int(profile["person_emp_length"])
    return {
        "profile": profile,
        "record_no": int(row["record_no"]),
        "defaulted": bool(row["loan_status"] == 1),
    }
