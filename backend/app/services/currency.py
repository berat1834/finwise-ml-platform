"""Converts application amounts between lira, dollars and the model's own unit.

The model was trained on dollar amounts of people who live on dollars. A lira amount is
therefore converted with purchasing power parity, not with the exchange rate: at the
exchange rate an ordinary Turkish salary would look like extreme poverty to the model.
"""

from dataclasses import dataclass

# World Bank, PA.NUS.PRVT.PP (household consumption), Türkiye, 2025, read on 2026-12-20:
# https://data.worldbank.org/indicator/PA.NUS.PRVT.PP?locations=TR
# The same value is used in frontend/src/lib/currency.ts; update both once a year.
TL_PER_MODEL_DOLLAR = 17.74


@dataclass(frozen=True)
class Currency:
    code: str
    symbol: str
    rate: float  # units of this currency per model dollar
    max_income: int
    min_loan: int
    max_loan: int

    def to_model(self, amount: float) -> float:
        return amount / self.rate

    def format(self, amount: float) -> str:
        return f"{amount:,.0f} {self.symbol}".replace(",", ".")


CURRENCIES = {
    "USD": Currency("USD", "$", 1.0, 1_000_000, 500, 500_000),
    "TRY": Currency("TRY", "TL", TL_PER_MODEL_DOLLAR, 17_000_000, 10_000, 8_000_000),
}


def find_currency(code) -> Currency | None:
    """The requested currency; dollars when none is given and None when it is unknown."""
    return CURRENCIES.get(str(code or "USD").strip().upper())


def entered_amount(record, field: str) -> float:
    """A stored amount in the currency the applicant typed it in."""
    return round(
        float(getattr(record, field) or 0.0) * (record.currency_rate or 1.0), 2
    )


def format_entered(record, field: str) -> str:
    return CURRENCIES[record.currency or "USD"].format(entered_amount(record, field))


def format_totals(rows) -> str:
    """Joins (currency code, dollar amount, rate) rows into one text such as "90.000 TL + 500 $"."""
    totals: dict[str, float] = {}
    for code, amount, rate in rows:
        totals[code or "USD"] = totals.get(code or "USD", 0.0) + float(
            amount or 0.0
        ) * (rate or 1.0)
    return (
        " + ".join(
            CURRENCIES[code].format(totals[code])
            for code in ("TRY", "USD")
            if code in totals
        )
        or "0"
    )
