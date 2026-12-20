"""Scores a list of applications at once, e.g. the rows of an uploaded CSV file."""

import io

import numpy as np
import pandas as pd

from app.ml.inference import predict_rejection_proba
from app.services.mining_service import PROFILE_FIELDS, _demo_customers
from app.utils.data_utils import engineer_features, remove_leakage_columns

MAX_ROWS = 2000
REQUIRED = (
    "person_age",
    "person_income",
    "person_emp_length",
    "person_home_ownership",
    "loan_amnt",
    "loan_intent",
    "cb_person_default_on_file",
    "cb_person_cred_hist_length",
)
# Not used by the model, so a file does not need them
_UNUSED_DEFAULTS = {"loan_grade": "B", "loan_int_rate": 10.0}
_BANDS = [(0, 0.1), (0.1, 0.2), (0.2, 0.3), (0.3, 0.5), (0.5, 1.0)]


class BatchError(ValueError):
    """The file cannot be used; the message is shown to the user."""


def read_rows(text) -> pd.DataFrame:
    if not isinstance(text, str) or not text.strip():
        raise BatchError("Dosya boş.")
    header = text.lstrip("\ufeff").splitlines()[0]
    try:
        rows = pd.read_csv(
            io.StringIO(text.lstrip("\ufeff")),
            sep=";" if ";" in header else ",",
            nrows=MAX_ROWS + 1,
        )
    except (ValueError, pd.errors.ParserError):
        raise BatchError(
            "Dosya okunamadı. CSV biçiminde kaydedip yeniden deneyin."
        ) from None
    rows.columns = [str(c).strip() for c in rows.columns]
    missing = [c for c in REQUIRED if c not in rows.columns]
    if missing:
        raise BatchError(f"Dosyada şu sütunlar eksik: {', '.join(missing)}.")
    if rows.empty:
        raise BatchError("Dosyada başvuru satırı yok.")
    if len(rows) > MAX_ROWS:
        raise BatchError(
            f"Bir dosyada en fazla {MAX_ROWS:,} başvuru olabilir.".replace(",", ".")
        )
    return rows


def sample_rows() -> pd.DataFrame:
    """Held-out dataset records, so the known outcomes can be compared with the predictions."""
    return _demo_customers()[[*PROFILE_FIELDS, "loan_status"]]


def evaluate_batch(rows: pd.DataFrame, parse, model, threshold: float) -> dict:
    """``parse`` validates one row and raises ValueError with a message for the user."""
    parsed, lines, errors = [], [], []
    for line, record in enumerate(
        rows.to_dict("records"), start=2
    ):  # line 1 is the header
        values = {k: v for k, v in record.items() if not pd.isna(v)}
        try:
            parsed.append(parse({**_UNUSED_DEFAULTS, **values, "currency": "USD"}))
            lines.append(line)
        except ValueError as exc:
            errors.append({"line": line, "error": str(exc)})
    if not parsed:
        raise BatchError(
            f"Hiçbir satır değerlendirilemedi. İlk sorun, satır {errors[0]['line']}: {errors[0]['error']}"
        )

    table = pd.DataFrame(parsed)
    risk = predict_rejection_proba(
        model, remove_leakage_columns(engineer_features(table))
    )
    rejected = risk >= threshold

    outcome = None
    if "loan_status" in rows.columns:
        known = pd.to_numeric(rows["loan_status"], errors="coerce").to_numpy()[
            np.array(lines) - 2
        ]
        if np.isin(known, [0, 1]).all():
            outcome = known.astype(int)

    bands = []
    for low, high in _BANDS:
        mask = (risk >= low) & ((risk < high) | (high == 1.0))
        bands.append(
            {
                "band": f"%{low * 100:.0f}-{high * 100:.0f}",
                "count": int(mask.sum()),
                "actual": (
                    round(float(outcome[mask].mean()), 4)
                    if outcome is not None and mask.any()
                    else None
                ),
            }
        )

    order = np.argsort(-risk, kind="stable")
    return {
        "evaluated": len(parsed),
        "skipped": len(errors),
        "errors": errors[:10],
        "threshold": threshold,
        "approved": int((~rejected).sum()),
        "rejected": int(rejected.sum()),
        "average_risk": round(float(risk.mean()), 4),
        "approved_amount": float(table.loc[~rejected, "loan_amnt"].sum()),
        "accuracy": (
            round(float((rejected == (outcome == 1)).mean()), 4)
            if outcome is not None
            else None
        ),
        "bands": bands,
        "items": [
            {
                "line": lines[i],
                "age": int(table.at[i, "person_age"]),
                "income": float(table.at[i, "person_income"]),
                "amount": float(table.at[i, "loan_amnt"]),
                "risk": round(float(risk[i]), 4),
                "approved": not bool(rejected[i]),
                "defaulted": bool(outcome[i]) if outcome is not None else None,
            }
            for i in order.tolist()
        ],
    }
