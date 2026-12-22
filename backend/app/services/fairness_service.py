import logging

import pandas as pd

from app.models.models import Application, db

logger = logging.getLogger(__name__)


class FairnessService:
    """
    Centralized service for evaluating model fairness, particularly
    the ECOA 80% Rule (Disparate Impact ratio) for Q1 vs Q5 income groups.
    """

    MIN_DISPARATE_IMPACT_RATIO = 0.80  # Legal standard (80% rule)
    ALERT_THRESHOLD_RATIO = 0.85  # Internal proactive alert threshold
    MIN_SAMPLE_SIZE = 100  # 20 decisions per income quintile

    @classmethod
    def calculate_disparate_impact(cls, q1_rate: float, q5_rate: float) -> float:
        """
        Calculate the Disparate Impact (DI) ratio between protected class (Q1)
        and reference class (Q5).
        """
        if not q5_rate or q5_rate <= 0:
            return 0.0

        ratio = q1_rate / q5_rate
        return float(ratio)

    @classmethod
    def check_80_percent_rule(cls, q1_rate: float, q5_rate: float) -> dict:
        """
        Evaluate if the approval rates pass the ECOA 80% rule.
        Returns a dictionary with the results.
        """
        di_ratio = cls.calculate_disparate_impact(q1_rate, q5_rate)
        passes_rule = di_ratio >= cls.MIN_DISPARATE_IMPACT_RATIO
        alert_triggered = di_ratio < cls.ALERT_THRESHOLD_RATIO

        result = {
            "di_ratio": di_ratio,
            "passes_80_rule": passes_rule,
            "alert_triggered": alert_triggered,
            "q1_rate": q1_rate,
            "q5_rate": q5_rate,
            "recommendation": "",
        }

        if alert_triggered:
            result["recommendation"] = (
                f"Warning: DI ratio is {di_ratio:.2f}. "
                "Review threshold or re-calibrate model for fairness."
            )

        return result

    @classmethod
    def summarize_applications(cls, window: int = 1000) -> dict:
        """Approval rate per income quintile over the latest decisions.

        Values are None when fewer than MIN_SAMPLE_SIZE decisions exist.
        """
        final = db.func.coalesce(Application.final_decision, Application.decision)
        rows = (
            db.session.query(Application.person_income, final)
            .order_by(Application.created_at.desc())
            .limit(window)
            .all()
        )
        summary = {
            "status": "insufficient_data",
            "sample_size": len(rows),
            "approval_rates": {},
            "di_ratio": None,
            "passes_80_rule": None,
            "alert_triggered": False,
            "recommendation": f"At least {cls.MIN_SAMPLE_SIZE} decisions are required.",
        }
        if len(rows) < cls.MIN_SAMPLE_SIZE:
            return summary

        df = pd.DataFrame([tuple(r) for r in rows], columns=["income", "decision"])
        # rank() breaks ties so that repeated incomes still give five groups
        df["quintile"] = pd.qcut(
            df["income"].rank(method="first"), 5, labels=["Q1", "Q2", "Q3", "Q4", "Q5"]
        )
        approved = df["decision"].eq("ONAYLANDI")
        rates = (approved.groupby(df["quintile"], observed=True).mean() * 100).round(2)
        summary["approval_rates"] = {str(k): float(v) for k, v in rates.items()}

        if summary["approval_rates"]["Q5"] == 0:
            summary["recommendation"] = (
                "Reference group has no approvals; ratio is undefined."
            )
            return summary

        check = cls.check_80_percent_rule(
            summary["approval_rates"]["Q1"], summary["approval_rates"]["Q5"]
        )
        summary.update(
            status="ok",
            di_ratio=check["di_ratio"],
            passes_80_rule=check["passes_80_rule"],
            alert_triggered=check["alert_triggered"],
            recommendation=check["recommendation"],
        )
        return summary
