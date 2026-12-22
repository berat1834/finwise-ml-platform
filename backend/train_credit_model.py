"""Train the credit model used by the application (XGBoost).

    cd backend && python train_credit_model.py && python build_mining_report.py

The risk shown to users must mean what it says: of 100 people with a 30% risk, about 30
should fail to pay. The model is therefore trained without class weights, and the
approval limit is chosen afterwards on the validation records.
"""

import json
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import (
    accuracy_score,
    brier_score_loss,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline

from app.ml.inference import predict_rejection_proba
from app.ml.model_constants import PRODUCTION_META_PATH, PRODUCTION_MODEL_PATH
from app.utils.data_utils import TARGET_COL, build_feature_lists
from training_pipeline import RANDOM_STATE, build_pipeline, load_data, split_dataset


def income_equality(X: pd.DataFrame, rejected) -> float:
    """Approval rate of the lowest income fifth divided by that of the highest."""
    fifth = pd.qcut(X["person_income"].rank(method="first"), 5, labels=False)
    rates = (
        pd.Series(1 - np.asarray(rejected, dtype=int), index=X.index)
        .groupby(fifth)
        .mean()
    )
    return round(float(rates.iloc[0] / rates.iloc[-1]), 4)


def evaluate_model(model, X_test, y_test, threshold: float) -> dict:
    """Measure accuracy and fairness with the same scoring the API uses."""
    proba = predict_rejection_proba(model, X_test)
    rejected = (proba >= threshold).astype(int)
    approved = pd.Series(1 - rejected, index=X_test.index)
    home_rates = approved.groupby(X_test["person_home_ownership"]).mean()
    return {
        "accuracy": round(float(accuracy_score(y_test, rejected)), 4),
        "roc_auc": round(float(roc_auc_score(y_test, proba)), 4),
        "brier": round(float(brier_score_loss(y_test, proba)), 4),
        "reject_precision": round(float(precision_score(y_test, rejected)), 4),
        "reject_recall": round(float(recall_score(y_test, rejected)), 4),
        "approval_rate": round(float(approved.mean()), 4),
        "income_di_ratio": income_equality(X_test, rejected),
        "home_ownership_di_ratio": round(float(home_rates.min() / home_rates.max()), 4),
        "test_size": int(len(X_test)),
    }


def xgboost_model(cat_cols, num_cols) -> Pipeline:
    """The untrained model, also used by the cross-validation in build_mining_report.py."""
    return Pipeline(
        [
            ("pre", build_pipeline(cat_cols, num_cols).named_steps["pre"]),
            (
                "clf",
                xgb.XGBClassifier(
                    n_estimators=400,
                    max_depth=5,
                    learning_rate=0.05,
                    subsample=0.9,
                    colsample_bytree=0.8,
                    min_child_weight=5,
                    n_jobs=-1,
                    random_state=RANDOM_STATE,
                ),
            ),
        ]
    )


def main() -> None:
    df = load_data("credit_risk_dataset.csv")
    cat_cols, num_cols = build_feature_lists(df)
    X = pd.DataFrame(df[cat_cols + num_cols])
    X_tr, X_val, X_test, y_tr, y_val, y_test = split_dataset(X, df[TARGET_COL])

    model = xgboost_model(cat_cols, num_cols).fit(X_tr, y_tr)

    # Round limits only: "40%" can be explained to a user, "38.7%" cannot
    val_proba = predict_rejection_proba(model, X_val)
    limits = [round(v, 2) for v in np.arange(0.20, 0.61, 0.05)]
    threshold = float(max(limits, key=lambda t: f1_score(y_val, val_proba >= t)))
    metrics = evaluate_model(model, X_test, y_test, threshold)

    now = datetime.now(timezone.utc)
    meta = {
        "created_at": now.isoformat(),
        "model": "XGBoost",
        "threshold": threshold,
        "categorical_cols": cat_cols,
        "numeric_cols": num_cols,
        "version": now.strftime("%Y%m%d%H%M%S"),
        "metrics": metrics,
    }
    joblib.dump(model, PRODUCTION_MODEL_PATH, compress=3)
    with open(PRODUCTION_META_PATH, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
        f.write("\n")
    print(json.dumps({"threshold": threshold, **metrics}, indent=2))


if __name__ == "__main__":
    main()
