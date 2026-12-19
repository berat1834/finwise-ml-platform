"""Turkish, jargon-free explanations of credit decisions for non-technical users."""

FRAUD_FILTER_VERSION = "fraud_filter"


def _percent(value: float) -> str:
    return f"%{value * 100:.0f}"


def _factor_sentence(feature: str, row: dict, raises_risk: bool) -> str | None:
    """One sentence about a factor, or None for factors that should not be shown."""
    if feature == "loan_percent_income":
        ratio = _percent(float(row["loan_percent_income"]))
        return f"İstenen kredi, yıllık gelirin {ratio} kadarı. " + (
            "Bu oran yüksek." if raises_risk else "Bu oran makul."
        )
    if feature == "loan_amnt":
        return "İstenen kredi tutarı yüksek." if raises_risk else "İstenen kredi tutarı makul."
    if feature == "person_income":
        return "Yıllık gelir görece düşük." if raises_risk else "Yıllık gelir yeterli düzeyde."
    if feature == "cb_person_cred_hist_length":
        years = int(row["cb_person_cred_hist_length"])
        return f"Kredi geçmişi {years} yıl. " + ("Daha uzun bir geçmiş güven verir." if raises_risk else "Bu süre güven veriyor.")
    if feature == "person_emp_length":
        years = int(row["person_emp_length"])
        if years == 0:
            return "Çalışma süresi 1 yıldan az."
        return f"Çalışma süresi {years} yıl. " + ("Daha uzun süre güven verir." if raises_risk else "Bu süre güven veriyor.")
    if feature == "cb_person_default_on_file":
        return (
            "Geçmişte ödenmemiş bir borç kaydı var."
            if str(row["cb_person_default_on_file"]).upper() == "Y"
            else "Geçmişte ödenmemiş borç kaydı yok."
        )
    if feature == "person_home_ownership":
        return None
    return None


def describe_factors(row: dict, factors: list) -> list[dict]:
    """Translate model factors to sentences; ``effect`` is "olumlu" or "olumsuz"."""
    result = []
    for factor in factors or []:
        contribution = float(factor.get("contribution", 0.0))
        if contribution == 0:
            continue
        # SHAP names from the pipeline look like "num__person_income" or "cat__x_Y"
        name = str(factor.get("feature", "")).split("__")[-1]
        feature = next((key for key in row if name == key or name.startswith(f"{key}_")), name)
        text = _factor_sentence(feature, row, contribution > 0)
        if text and all(text != item["text"] for item in result):
            result.append({"text": text, "effect": "olumsuz" if contribution > 0 else "olumlu"})
    return result


def decision_summary(approved: bool, rejection_probability: float, threshold: float) -> str:
    risk, limit = _percent(rejection_probability), _percent(threshold)
    if approved:
        return f"Geri ödenmeme riski {risk} olarak tahmin edildi. {limit} sınırının altında olduğu için başvuru uygun bulundu."
    return f"Geri ödenmeme riski {risk} olarak tahmin edildi. {limit} sınırına ulaştığı için başvuru uygun bulunmadı."


FRAUD_SUMMARY = "Girilen bilgilerde tutarsızlık bulunduğu için başvuru değerlendirmeye alınmadı. Bilgileri kontrol edip yeniden deneyin."

_GENERAL_HELP = (
    "Başvuru formunu doldurup \"Başvuruyu Değerlendir\" düğmesine basın. Sonuç çıkınca bana "
    "\"Neden bu karar verildi?\" veya \"Onay şansımı nasıl artırırım?\" diye sorabilirsiniz."
)


def _lower_tr(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower()


def answer_question(question: str, decision: dict | None) -> str:
    """Answer from the stored decision only; never guess reasons that were not recorded.

    ``decision`` has the keys approved, summary, factors and is None before an evaluation.
    """
    q = _lower_tr(question)
    if decision is None:
        return _GENERAL_HELP

    negatives = [f["text"] for f in decision["factors"] if f["effect"] == "olumsuz"]
    positives = [f["text"] for f in decision["factors"] if f["effect"] == "olumlu"]

    if any(word in q for word in ("artır", "artir", "tavsiye", "öneri", "oneri", "ne yap", "nasıl onay", "nasil onay", "iyileş", "iyiles")):
        if decision["approved"]:
            return "Başvuru zaten uygun bulundu. Daha düşük bir tutar istemek riski genellikle azaltır."
        tips = "Daha düşük bir kredi tutarı deneyin, mevcut borçlarınızı düzenli ödeyin ve kredi geçmişinizin uzamasını bekleyin."
        return f"{tips} \"Ne değişirse sonuç değişir?\" bölümünde farklı tutarların etkisini görebilirsiniz."

    if any(word in q for word in ("neden", "sebep", "niye", "niçin", "nicin", "why", "faktör", "faktor", "karar")):
        details = positives if decision["approved"] else negatives
        return " ".join([decision["summary"], *(["Öne çıkanlar:", *details[:3]] if details else [])])

    if any(word in q for word in ("risk", "olasılık", "olasilik", "ihtimal")):
        return decision["summary"]

    return (
        "Bu soruya hazır bir yanıtım yok. Şunları sorabilirsiniz: \"Neden bu karar verildi?\", "
        "\"Risk ne kadar?\", \"Onay şansımı nasıl artırırım?\""
    )
