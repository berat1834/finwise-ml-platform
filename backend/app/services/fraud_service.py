import os
import random

RULES = {
    "work_years": "Çalışma süresi yaşa uymuyor",
    "loan_too_high": "Kiracının istediği tutar gelirine göre çok yüksek",
}


class FraudService:
    """
    Finds contradictory information with fixed rules. A hit is a reason to check the
    application, not proof of fraud: the dataset has no fraud labels to learn from.
    """

    @classmethod
    def evaluate(cls, data: dict) -> dict:
        """
        Evaluates the input data against fraud rules and mock official APIs.
        Returns a dictionary with fraud analysis results.
        """
        is_fraud = False
        fraud_score = 0
        reasons = []
        rules = []

        try:
            person_age = int(data.get("person_age", 0))
            person_emp_length = int(data.get("person_emp_length", 0))
            person_income = float(data.get("person_income", 0.0))
            loan_percent_income = float(data.get("loan_percent_income", 0.0))
        except (ValueError, TypeError):
            return {
                "is_fraud": True,
                "score": 100,
                "reasons": ["Girilen bilgiler okunamadı."],
                "rules": [],
            }

        # Rule 1: Age vs Employment Length Anomaly
        # You cannot have worked longer than (Age - 18) years realistically
        if person_age - person_emp_length < 18:
            is_fraud = True
            fraud_score += 80
            rules.append("work_years")
            reasons.append(
                f"{person_age} yaşındaki birinin {person_emp_length} yıl çalışmış olması mümkün görünmüyor."
            )

        # Rule 2: Extreme Loan Percent Income without property
        # Trying to borrow > 80% of income while renting
        home_ownership = data.get("person_home_ownership", "").upper()
        if loan_percent_income > 0.8 and home_ownership == "RENT":
            is_fraud = True
            fraud_score += 60
            rules.append("loan_too_high")
            reasons.append(
                "Kirada oturan biri için istenen kredi, gelire göre çok yüksek."
            )

        # Rule 3 (demo only): simulated Open Banking income mismatch.
        # The result is random, not evidence, so it must never run unless explicitly enabled.
        if os.getenv("FRAUD_DEMO_INCOME_CHECK", "false").strip().lower() == "true":
            rng = random.Random(person_age + int(person_income))
            if rng.random() < 0.15:
                official_income = person_income * 0.6
                is_fraud = True
                fraud_score += 90
                reasons.append(
                    f"[DEMO] Açık Bankacılık Uyuşmazlığı: Beyan edilen gelir ({person_income} TL) ile simüle edilen kayıt ({official_income} TL) uyuşmuyor."
                )

        # Cap score at 100
        fraud_score = min(fraud_score, 100)

        # If score is > 70, we flag it as critical fraud
        if fraud_score >= 70:
            is_fraud = True

        return {
            "is_fraud": is_fraud,
            "score": fraud_score,
            "reasons": reasons,
            "rules": rules,
        }
