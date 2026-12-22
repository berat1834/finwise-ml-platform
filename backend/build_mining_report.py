"""Build the data used by the "Veri Madenciliği" screen.

Every number shown on that screen is computed here from the dataset and the model in
use. Run it again after changing the dataset or retraining:

    cd backend && python build_mining_report.py

Outputs:
    data/mining_report.json   - exploration, rules, segments and model results
    data/demo_customers.csv   - held-out records served by the simulated TCKN lookup
"""

import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from app.ml.inference import predict_rejection_proba
from app.ml.model_constants import PRODUCTION_META_PATH, PRODUCTION_MODEL_PATH
from app.services.apriori import credit_items, rules_for
from app.utils.data_utils import (
    LEAKAGE_COLS,
    build_feature_lists,
    clean_records,
    engineer_features,
    load_credit_data,
)
from fair_random_forest import train_fair_model
from sklearn.base import clone
from sklearn.cluster import KMeans
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
    silhouette_score,
)
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier
from train_credit_model import income_equality, xgboost_model
from training_pipeline import RANDOM_STATE, build_pipeline, split_dataset

DATA_DIR = Path(__file__).resolve().parent / "data"
REPORT_PATH = DATA_DIR / "mining_report.json"
DEMO_PATH = DATA_DIR / "demo_customers.csv"
TARGET = "loan_status"
DEMO_SIZE = 500


def default_rates(df: pd.DataFrame, groups: pd.Series) -> list[dict]:
    table = df.groupby(groups, observed=True)[TARGET].agg(["mean", "size"])
    return [
        {
            "group": str(k),
            "default_rate": round(float(r["mean"]), 4),
            "count": int(r["size"]),
        }
        for k, r in table.iterrows()
    ]


def score(X, y_true, proba, threshold: float) -> dict:
    pred = (proba >= threshold).astype(int)
    return {
        "accuracy": round(float(accuracy_score(y_true, pred)), 4),
        "precision": round(float(precision_score(y_true, pred)), 4),
        "recall": round(float(recall_score(y_true, pred)), 4),
        "f1": round(float(f1_score(y_true, pred)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, proba)), 4),
        "income_equality": income_equality(X, pred),
    }


def calibration(y_true, proba) -> list[dict]:
    """Predicted risk next to the share that really failed to pay, per risk band."""
    edges = [0, 0.05, 0.1, 0.2, 0.3, 0.4, 0.6, 0.8, 1.0]
    bands = pd.cut(
        proba,
        edges,
        include_lowest=True,
        labels=[f"%{a * 100:.0f}-{b * 100:.0f}" for a, b in zip(edges, edges[1:])],
    )
    table = pd.DataFrame({"p": proba, "y": np.asarray(y_true)}).groupby(
        bands, observed=True
    )
    return [
        {
            "band": str(k),
            "count": len(g),
            "predicted": round(float(g["p"].mean()), 4),
            "actual": round(float(g["y"].mean()), 4),
        }
        for k, g in table
    ]


def limit_outcomes(y_true, proba, amounts) -> list[dict]:
    """What each approval limit would have meant for the test records."""
    y, amount = np.asarray(y_true), np.asarray(amounts, dtype=float)
    rows = []
    for limit in (round(v, 2) for v in np.arange(0.05, 0.96, 0.05)):
        approved = proba < limit
        rows.append(
            {
                "limit": float(limit),
                "approved": int(approved.sum()),
                "missed": int((approved & (y == 1)).sum()),
                "good_rejected": int((~approved & (y == 0)).sum()),
                "paid_amount": int(amount[approved & (y == 0)].sum()),
                "lost_amount": int(amount[approved & (y == 1)].sum()),
            }
        )
    return rows


def compare_algorithms(X_tr, y_tr, X_te, y_te, cat_cols, num_cols) -> list[dict]:
    """Train the alternatives on the same split; none of them is deployed."""
    algorithms = {
        "Lojistik Regresyon": LogisticRegression(max_iter=2000),
        "Karar Ağacı": DecisionTreeClassifier(max_depth=6, random_state=RANDOM_STATE),
        "Random Forest": RandomForestClassifier(
            n_estimators=200, n_jobs=-1, random_state=RANDOM_STATE
        ),
    }
    pre = build_pipeline(cat_cols, num_cols).named_steps["pre"]
    rows = []
    for name, algorithm in algorithms.items():
        model = Pipeline([("pre", clone(pre)), ("clf", algorithm)]).fit(X_tr, y_tr)
        rows.append(
            {
                "name": name,
                "in_use": False,
                **score(X_te, y_te, model.predict_proba(X_te)[:, 1], 0.5),
            }
        )
        print(f"  {name}: {rows[-1]}")
    fair = train_fair_model(X_tr, y_tr)
    rows.append(
        {
            "name": "Gelir eşitlikli Random Forest",
            "in_use": False,
            **score(X_te, y_te, predict_rejection_proba(fair, X_te), 0.5),
        }
    )
    return rows


def cross_validate(X, y, cat_cols, num_cols, threshold: float) -> dict:
    """5-fold cross-validation on the training and validation records only.

    The test records stay unseen. Each method is scored with the same limit as in the
    comparison table, so the two can be read side by side.
    """
    pre = build_pipeline(cat_cols, num_cols).named_steps["pre"]
    methods = {
        "Lojistik Regresyon": (
            lambda: Pipeline(
                [("pre", clone(pre)), ("clf", LogisticRegression(max_iter=2000))]
            ),
            0.5,
        ),
        "Karar Ağacı": (
            lambda: Pipeline(
                [
                    ("pre", clone(pre)),
                    (
                        "clf",
                        DecisionTreeClassifier(max_depth=6, random_state=RANDOM_STATE),
                    ),
                ]
            ),
            0.5,
        ),
        "Random Forest": (
            lambda: Pipeline(
                [
                    ("pre", clone(pre)),
                    (
                        "clf",
                        RandomForestClassifier(
                            n_estimators=200, n_jobs=-1, random_state=RANDOM_STATE
                        ),
                    ),
                ]
            ),
            0.5,
        ),
        "XGBoost": (lambda: xgboost_model(cat_cols, num_cols), threshold),
    }
    folds = list(
        StratifiedKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE).split(X, y)
    )
    rows = []
    for name, (make, limit) in methods.items():
        scores = {"roc_auc": [], "f1": [], "accuracy": [], "recall": []}
        for train_idx, test_idx in folds:
            model = make().fit(X.iloc[train_idx], y.iloc[train_idx])
            proba = predict_rejection_proba(model, X.iloc[test_idx])
            truth, pred = y.iloc[test_idx], proba >= limit
            scores["roc_auc"].append(roc_auc_score(truth, proba))
            scores["f1"].append(f1_score(truth, pred))
            scores["accuracy"].append(accuracy_score(truth, pred))
            scores["recall"].append(recall_score(truth, pred))
        rows.append(
            {
                "name": name,
                "in_use": name == "XGBoost",
                **{
                    f"{k}_{stat}": round(float(fn(v)), 4)
                    for k, v in scores.items()
                    for stat, fn in (("mean", np.mean), ("std", np.std))
                },
            }
        )
        print(f"  CV {name}: {rows[-1]}")
    # Approving everyone: the accuracy any model has to beat
    majority = np.array(
        [1 - y.iloc[test_idx].mean() for _, test_idx in folds], dtype=float
    )
    return {
        "folds": len(folds),
        "records": int(len(X)),
        "items": rows,
        "baseline": {
            "name": "Herkese onay ver",
            "accuracy_mean": round(float(majority.mean()), 4),
            "accuracy_std": round(float(majority.std()), 4),
            "roc_auc_mean": 0.5,
            "f1_mean": 0.0,
            "recall_mean": 0.0,
        },
    }


def association_rules(df: pd.DataFrame) -> dict:
    """Apriori: which combinations of facts go together with not paying."""
    settings = {"min_support": 0.01, "min_confidence": 0.5, "max_len": 3}
    rules = rules_for(credit_items(df), df[TARGET], **settings)
    return {
        **settings,
        "base_rate": round(float(df[TARGET].mean()), 4),
        "found": len(rules),
        "items": rules[:10],
    }


def permutation_importance(model, X, y, threshold: float) -> list[dict]:
    """Accuracy lost when one raw input is shuffled (derived columns follow their source)."""
    base = accuracy_score(y, predict_rejection_proba(model, X) >= threshold)
    rng = np.random.default_rng(RANDOM_STATE)
    inputs = [
        "person_age",
        "person_income",
        "person_emp_length",
        "loan_amnt",
        "loan_intent",
        "person_home_ownership",
        "cb_person_default_on_file",
        "cb_person_cred_hist_length",
    ]
    result = []
    for column in inputs:
        losses = []
        for _ in range(3):
            shuffled = X.copy()
            shuffled[column] = rng.permutation(shuffled[column].to_numpy())
            shuffled["loan_percent_income"] = (
                shuffled["loan_amnt"] / shuffled["person_income"]
            ).round(2)
            shuffled = engineer_features(shuffled)
            losses.append(
                base
                - accuracy_score(
                    y, predict_rejection_proba(model, shuffled) >= threshold
                )
            )
        result.append(
            {
                "feature": column,
                "importance": round(max(0.0, float(np.mean(losses))), 4),
            }
        )
    return sorted(result, key=lambda r: -r["importance"])


def extract_rules(df: pd.DataFrame) -> list[dict]:
    """Readable IF-THEN rules from a small decision tree."""
    X = pd.DataFrame(
        {
            "ratio": df["loan_percent_income"],
            "income": df["person_income"],
            "emp": df["person_emp_length"].fillna(df["person_emp_length"].median()),
            "rent": (df["person_home_ownership"] == "RENT").astype(int),
            "default": (df["cb_person_default_on_file"] == "Y").astype(int),
        }
    )
    tree = DecisionTreeClassifier(
        max_depth=3, min_samples_leaf=500, random_state=RANDOM_STATE
    ).fit(X, df[TARGET])
    t = tree.tree_
    leaves = tree.apply(X)

    def walk(node: int, bounds: dict):
        if t.children_left[node] == -1:
            mask = leaves == node
            yield {
                "conditions": describe(bounds),
                "default_rate": round(float(df.loc[mask, TARGET].mean()), 4),
                "count": int(mask.sum()),
            }
            return
        name, cut = X.columns[t.feature[node]], float(t.threshold[node])
        low, high = bounds.get(name, (None, None))
        yield from walk(t.children_left[node], {**bounds, name: (low, cut)})
        yield from walk(t.children_right[node], {**bounds, name: (cut, high)})

    def describe(bounds: dict) -> list[str]:
        texts = []
        for name, (low, high) in bounds.items():
            if name == "rent":
                texts.append(
                    "kirada oturuyor" if low is not None else "kirada oturmuyor"
                )
            elif name == "default":
                texts.append(
                    "ödenmemiş borç kaydı var"
                    if low is not None
                    else "ödenmemiş borç kaydı yok"
                )
            else:
                show = {
                    "ratio": lambda v: f"%{v * 100:.0f}",
                    "income": lambda v: f"{v:,.0f} $".replace(",", "."),
                    "emp": lambda v: f"{v:.0f} yıl",
                }[name]
                label = {
                    "ratio": "kredi/gelir oranı",
                    "income": "yıllık gelir",
                    "emp": "çalışma süresi",
                }[name]
                if low is not None and high is not None:
                    texts.append(f"{label} {show(low)} ile {show(high)} arasında")
                else:
                    texts.append(
                        f"{label} {show(low)} üstünde"
                        if low is not None
                        else f"{label} en fazla {show(high)}"
                    )
        return texts

    return sorted(walk(0, {}), key=lambda r: -r["default_rate"])


def find_segments(df: pd.DataFrame) -> dict:
    """K-Means customer segments; the loan outcome is not used to build them."""
    raw = pd.DataFrame(
        {
            "age": df["person_age"],
            "income": df["person_income"],
            "emp": df["person_emp_length"].fillna(df["person_emp_length"].median()),
            "amount": df["loan_amnt"],
            "ratio": df["loan_percent_income"],
        }
    )
    Z = StandardScaler().fit_transform(raw.assign(income=np.log(raw["income"])))
    scores = {}
    fitted = {}
    for k in range(3, 7):
        fitted[k] = KMeans(n_clusters=k, n_init=10, random_state=RANDOM_STATE).fit(Z)
        scores[k] = float(
            silhouette_score(
                Z, fitted[k].labels_, sample_size=5000, random_state=RANDOM_STATE
            )
        )
    best = max(scores, key=scores.get)
    table = raw.assign(
        label=fitted[best].labels_, target=df[TARGET].to_numpy()
    ).groupby("label")
    segments = [
        {
            "count": int(len(g)),
            "age": round(float(g["age"].mean())),
            "income": round(float(g["income"].median())),
            "employment": round(float(g["emp"].mean()), 1),
            "amount": round(float(g["amount"].median())),
            "ratio": round(float(g["ratio"].mean()), 3),
            "default_rate": round(float(g["target"].mean()), 4),
        }
        for _, g in table
    ]
    return {
        "k": best,
        "silhouette": round(scores[best], 3),
        "items": sorted(segments, key=lambda s: -s["default_rate"]),
    }


def demo_customers(test: pd.DataFrame) -> pd.DataFrame:
    """Held-out records that satisfy the limits of the application form."""
    usable = test.dropna(subset=["person_emp_length", "loan_int_rate"])
    usable = usable[
        (usable["loan_amnt"] <= usable["person_income"])
        & (usable["person_age"] - usable["person_emp_length"] >= 18)
    ]
    return usable.sample(DEMO_SIZE, random_state=RANDOM_STATE)


def main() -> None:
    raw = load_credit_data("credit_risk_dataset.csv")
    cleaned = clean_records(raw)
    df = engineer_features(cleaned)
    cat_cols, num_cols = build_feature_lists(df)
    X = pd.DataFrame(df[cat_cols + num_cols])
    X_tr, X_val, X_te, y_tr, y_val, y_te = split_dataset(X, df[TARGET])

    model = joblib.load(PRODUCTION_MODEL_PATH)
    with open(PRODUCTION_META_PATH, encoding="utf-8") as f:
        meta = json.load(f)
    threshold = float(meta["threshold"])
    proba = predict_rejection_proba(model, X_te)
    tn, fp, fn, tp = (
        int(v) for v in confusion_matrix(y_te, proba >= threshold).ravel()
    )
    fpr, tpr, _ = roc_curve(y_te, proba)

    print("Comparing algorithms...")
    comparison = compare_algorithms(X_tr, y_tr, X_te, y_te, cat_cols, num_cols)
    comparison.append(
        {"name": "XGBoost", "in_use": True, **score(X_te, y_te, proba, threshold)}
    )
    print("Cross-validating...")
    cv = cross_validate(
        pd.concat([X_tr, X_val]),
        pd.concat([y_tr, y_val]),
        cat_cols,
        num_cols,
        threshold,
    )

    quintiles = pd.qcut(
        df["person_income"].rank(method="first"),
        5,
        labels=["En düşük", "Düşük", "Orta", "Yüksek", "En yüksek"],
    )
    bands = pd.cut(
        df["loan_percent_income"],
        [-0.01, 0.1, 0.2, 0.3, 0.4, 1],
        labels=["%0-10", "%10-20", "%20-30", "%30-40", "%40 üstü"],
    )
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model_version": meta.get("version", "unknown"),
        "dataset": {
            "rows": int(len(raw)),
            "columns": int(raw.shape[1]),
            "default_rate": round(float(raw[TARGET].mean()), 4),
            "missing": {k: int(v) for k, v in raw.isna().sum().items() if v},
            "duplicates": int(raw.duplicated().sum()),
        },
        "preparation": {
            "outliers_removed": int(len(raw.drop_duplicates()) - len(cleaned)),
            "rows_after_cleaning": int(len(cleaned)),
            "dropped_columns": LEAKAGE_COLS,
            "derived_columns": ["age_group", "income_to_loan_ratio", "emp_stability"],
            "train": len(X_tr),
            "validation": len(X_val),
            "test": len(X_te),
        },
        "patterns": {
            "loan_ratio": default_rates(df, bands),
            "income": default_rates(df, quintiles),
            "home": default_rates(df, df["person_home_ownership"]),
            "intent": sorted(
                default_rates(df, df["loan_intent"]), key=lambda r: -r["default_rate"]
            ),
            "past_default": default_rates(df, df["cb_person_default_on_file"]),
        },
        "rules": extract_rules(df),
        "associations": association_rules(df),
        "segments": find_segments(df),
        "comparison": comparison,
        "cross_validation": cv,
        "threshold": threshold,
        "limits": limit_outcomes(y_te, proba, X_te["loan_amnt"]),
        "evaluation": {
            "calibration": calibration(y_te, proba),
            "confusion": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
            "roc": [
                {"fpr": round(float(a), 4), "tpr": round(float(b), 4)}
                for a, b in zip(fpr[::5], tpr[::5])
            ]
            + [{"fpr": 1.0, "tpr": 1.0}],
            "importance": permutation_importance(model, X_te, y_te, threshold),
        },
    }
    DATA_DIR.mkdir(exist_ok=True)
    REPORT_PATH.write_text(
        json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    demo_customers(raw.loc[X_te.index]).to_csv(DEMO_PATH, index_label="record_no")
    print(f"Saved {REPORT_PATH.name} and {DEMO_PATH.name}")


if __name__ == "__main__":
    main()
