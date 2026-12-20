"""Income-constrained Random Forest, kept as a comparison for the model in use.

It approves income groups at similar rates, but its output is a weighted vote of a few
predictors and not a probability, so it cannot tell a person how risky a loan is.
"""

import pandas as pd
from fairlearn.reductions import DemographicParity, ExponentiatedGradient
from sklearn.ensemble import RandomForestClassifier
from sklearn.pipeline import Pipeline

from training_pipeline import RANDOM_STATE, build_feature_lists, build_pipeline


def train_fair_model(X_tr: pd.DataFrame, y_tr: pd.Series) -> Pipeline:
    pre = build_pipeline(*build_feature_lists(X_tr)).named_steps["pre"].fit(X_tr)
    forest = RandomForestClassifier(
        n_estimators=50,
        max_depth=12,
        class_weight="balanced",
        n_jobs=1,
        random_state=RANDOM_STATE,
    )
    mitigator = ExponentiatedGradient(
        estimator=forest, constraints=DemographicParity(), eps=0.01, max_iter=15
    )
    mitigator.fit(
        pre.transform(X_tr),
        y_tr,
        sensitive_features=pd.qcut(X_tr["person_income"], q=4, labels=False),
    )
    return Pipeline([("pre", pre), ("clf", mitigator)])
