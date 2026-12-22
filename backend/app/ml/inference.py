"""Single scoring implementation shared by the API, training and fairness analysis."""

import numpy as np


def predict_rejection_proba(model, X) -> np.ndarray:
    """Return P(class 1 = reject) for every row of ``X``.

    Fairlearn's ExponentiatedGradient has no ``predict_proba`` and its ``predict``
    draws a random predictor per call, so the weighted vote of its predictors is
    used instead. That keeps decisions deterministic.
    """
    if hasattr(model, "predict_proba"):
        proba = np.asarray(model.predict_proba(X))
        classes = list(getattr(model, "classes_", [0, 1]))
        return proba[:, classes.index(1) if 1 in classes else 1]

    steps = getattr(model, "named_steps", {})
    clf = steps.get("clf", model)
    if hasattr(clf, "predictors_") and hasattr(clf, "weights_"):
        pre = steps.get("pre")
        features = pre.transform(X) if pre is not None else X
        score = np.zeros(features.shape[0])
        for weight, predictor in zip(clf.weights_, clf.predictors_):
            if weight > 0:
                score += weight * np.asarray(predictor.predict(features), dtype=float)
        return np.clip(score, 0.0, 1.0)

    return np.asarray(model.predict(X), dtype=float)
