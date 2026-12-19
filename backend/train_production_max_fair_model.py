import json
from datetime import datetime, timezone
import joblib
import pandas as pd

from sklearn.pipeline import Pipeline
from sklearn.metrics import accuracy_score, precision_score, recall_score, roc_auc_score
from fairlearn.reductions import ExponentiatedGradient, DemographicParity

from training_pipeline import load_data, build_pipeline, build_feature_lists, split_dataset
from app.ml.inference import predict_rejection_proba
from app.ml.model_constants import PRODUCTION_MODEL_PATH, PRODUCTION_META_PATH

THRESHOLD = 0.5


def evaluate_model(model, X_test, y_test, threshold=THRESHOLD) -> dict:
    """Measure accuracy and fairness with the same scoring the API uses."""
    proba = predict_rejection_proba(model, X_test)
    rejected = (proba >= threshold).astype(int)
    approved = pd.Series(1 - rejected, index=X_test.index)

    quintile = pd.qcut(X_test["person_income"].rank(method="first"), 5, labels=["Q1", "Q2", "Q3", "Q4", "Q5"])
    income_rates = approved.groupby(quintile, observed=True).mean()
    home_rates = approved.groupby(X_test["person_home_ownership"]).mean()
    return {
        "accuracy": round(float(accuracy_score(y_test, rejected)), 4),
        "roc_auc": round(float(roc_auc_score(y_test, proba)), 4),
        "reject_precision": round(float(precision_score(y_test, rejected)), 4),
        "reject_recall": round(float(recall_score(y_test, rejected)), 4),
        "approval_rate": round(float(approved.mean()), 4),
        "income_di_ratio": round(float(income_rates["Q1"] / income_rates["Q5"]), 4),
        "home_ownership_di_ratio": round(float(home_rates.min() / home_rates.max()), 4),
        "test_size": int(len(X_test)),
    }

def get_income_quartile(series):
    return pd.qcut(series, q=4, labels=['Q1', 'Q2', 'Q3', 'Q4'])

def main():
    print("Loading data for max fairness training...")
    df = load_data("credit_risk_dataset.csv")
    cat_cols, num_cols = build_feature_lists(df)
    
    # We will enforce Demographic Parity on 'income_quartile'
    df['income_quartile'] = get_income_quartile(df['person_income'])
    
    X = pd.DataFrame(df[cat_cols + num_cols])
    y = pd.Series(df['loan_status'])
    sensitive_features = pd.Series(df['income_quartile'])
    
    X_tr, X_val, X_test, y_tr, y_val, y_test = split_dataset(X, y)
    A_tr = sensitive_features.loc[X_tr.index]
    
    # Base model
    base_pipe = build_pipeline(cat_cols, num_cols)
    base_pipe.fit(X_tr, y_tr)
    
    print("Training Fairlearn ExponentiatedGradient with DemographicParity constraint...")
    from sklearn.base import clone
    clf = clone(base_pipe.named_steps['clf'])
    clf.n_jobs = 1  # Fairlearn doesn't always play well with n_jobs=-1
    # Optimize to prevent 7.4GB bloated model
    clf.n_estimators = 50
    clf.max_depth = 12
    
    preprocessor = base_pipe.named_steps['pre']
    X_tr_prep = preprocessor.transform(X_tr)
    
    mitigator = ExponentiatedGradient(
        estimator=clf,
        constraints=DemographicParity(),
        eps=0.01,
        max_iter=15
    )
    
    mitigator.fit(X_tr_prep, y_tr, sensitive_features=A_tr)
    
    # Create a new pipeline with the mitigator
    fair_pipe = Pipeline(steps=[
        ("pre", preprocessor),
        ("clf", mitigator)
    ])
    
    print("Evaluating fairness-optimized model...")
    metrics = evaluate_model(fair_pipe, X_test, y_test)
    print(json.dumps(metrics, indent=2))

    # Save model
    print("Saving max-fair model to production...")
    joblib.dump(fair_pipe, PRODUCTION_MODEL_PATH)
    
    now = datetime.now(timezone.utc)
    meta = {
        "created_at": now.isoformat(),
        "version": now.strftime("%Y%m%d%H%M%S"),
        "model": "Fairlearn_DemographicParity_RF",
        "fairness_strategy": "max_fairness",
        "threshold": THRESHOLD,
        "categorical_cols": cat_cols,
        "numeric_cols": num_cols,
        "metrics": metrics,
    }
    with open(PRODUCTION_META_PATH, "w") as f:
        json.dump(meta, f, indent=2)
    verdict = "meets" if metrics["income_di_ratio"] >= 0.80 else "DOES NOT meet"
    print(f"Done. Income DI ratio {metrics['income_di_ratio']:.3f} {verdict} the 80% rule.")

if __name__ == "__main__":
    main()
