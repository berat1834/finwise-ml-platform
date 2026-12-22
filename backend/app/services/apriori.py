"""Association rules with the Apriori algorithm, written out so each step can be followed.

Each record becomes a set of items such as "kirada oturuyor" or "kredi gelirin %30'undan
fazla". Apriori finds the item sets that occur often enough (support), growing them one
item at a time and only from sets that were frequent themselves. Rules "items -> did not
pay" are then kept when they are reliable (confidence) and clearly above the base rate
(lift).
"""

from itertools import combinations

import numpy as np
import pandas as pd


def frequent_itemsets(items: pd.DataFrame, min_support: float, max_len: int) -> dict:
    """{frozenset of column names: support}. Columns are boolean, one per item.

    Columns named "attribute=value" never combine two values of one attribute.
    """
    matrix = items.to_numpy(dtype=bool)
    names = list(items.columns)
    attribute = [n.split("=")[0] for n in names]
    n = len(items)

    support = matrix.mean(axis=0)
    level = {(i,): support[i] for i in range(len(names)) if support[i] >= min_support}
    found = dict(level)
    for size in range(2, max_len + 1):
        # Join sets that share all but their last item, then drop any candidate with an
        # infrequent subset: a set cannot be more frequent than its parts.
        keys = sorted(level)
        candidates = set()
        for a, b in combinations(keys, 2):
            if a[:-1] == b[:-1] and attribute[a[-1]] != attribute[b[-1]]:
                candidate = tuple(sorted(a + (b[-1],)))
                if all(sub in level for sub in combinations(candidate, size - 1)):
                    candidates.add(candidate)
        level = {}
        for candidate in candidates:
            value = matrix[:, candidate].all(axis=1).sum() / n
            if value >= min_support:
                level[candidate] = value
        found.update(level)
        if not level:
            break
    return {frozenset(names[i] for i in key): float(v) for key, v in found.items()}


def rules_for(
    items: pd.DataFrame,
    outcome: pd.Series,
    min_support: float = 0.01,
    min_confidence: float = 0.5,
    max_len: int = 3,
) -> list[dict]:
    """Rules "item set -> outcome", most surprising (highest lift) first.

    A rule is dropped when a shorter rule inside it is at least as reliable: adding an
    item must add something.
    """
    outcome = outcome.astype(bool).to_numpy()
    base = float(outcome.mean())
    matrix = items.to_numpy(dtype=bool)
    index = {name: i for i, name in enumerate(items.columns)}

    confidence = {}
    rows = []
    sets = frequent_itemsets(items, min_support, max_len)
    for itemset, support in sorted(sets.items(), key=lambda kv: len(kv[0])):
        covered = matrix[:, [index[name] for name in itemset]].all(axis=1)
        both = float((covered & outcome).mean())
        if both < min_support:
            continue
        conf = both / support
        confidence[itemset] = conf
        parents = [confidence.get(itemset - {name}, 0.0) for name in itemset]
        if len(itemset) > 1 and conf <= max(parents) + 0.02:
            continue
        if conf >= min_confidence:
            rows.append(
                {
                    "items": sorted(itemset),
                    "support": round(both, 4),
                    "confidence": round(conf, 4),
                    "lift": round(conf / base, 2),
                    "count": int((covered & outcome).sum()),
                }
            )
    return sorted(rows, key=lambda r: (-r["lift"], -r["support"]))


def credit_items(df: pd.DataFrame) -> pd.DataFrame:
    """One boolean column per readable item; every record has one item per attribute."""
    income_low, income_high = df["person_income"].quantile([1 / 3, 2 / 3])
    emp = df["person_emp_length"].fillna(df["person_emp_length"].median())

    def money(value):
        return f"{value:,.0f} $".replace(",", ".")

    groups = {
        "Yaş": pd.cut(
            df["person_age"],
            [0, 24, 34, 200],
            labels=["25 altı", "25-34", "35 ve üstü"],
        ),
        "Gelir": pd.cut(
            df["person_income"],
            [-1, income_low, income_high, np.inf],
            labels=[
                f"düşük ({money(income_low)} altı)",
                "orta",
                f"yüksek ({money(income_high)} üstü)",
            ],
        ),
        "Ev": df["person_home_ownership"].map(
            {
                "RENT": "kirada",
                "MORTGAGE": "ipotekli",
                "OWN": "kendi evi",
                "OTHER": "diğer",
            }
        ),
        "Kredi/gelir": pd.cut(
            df["loan_percent_income"],
            [-1, 0.1, 0.3, 2],
            labels=["%10 ve altı", "%10-30", "%30 üstü"],
        ),
        "Amaç": df["loan_intent"].map(
            {
                "EDUCATION": "eğitim",
                "MEDICAL": "sağlık",
                "VENTURE": "girişim",
                "PERSONAL": "kişisel",
                "DEBTCONSOLIDATION": "borç kapatma",
                "HOMEIMPROVEMENT": "ev yenileme",
            }
        ),
        "Eski borç kaydı": df["cb_person_default_on_file"].map(
            {"Y": "var", "N": "yok"}
        ),
        "Çalışma": pd.cut(
            emp, [-1, 1.99, 5, 200], labels=["2 yıldan az", "2-5 yıl", "5 yıldan fazla"]
        ),
    }
    return pd.get_dummies(
        pd.DataFrame({name: values.astype(str) for name, values in groups.items()}),
        prefix_sep="=",
    ).astype(bool)
